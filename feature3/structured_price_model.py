"""작은 표본에서도 설명 가능한 로그 가격 Ridge 기준가 후보 모델.

상태와 구성품은 명확한 순서가 있는 값이라 순서 없는 one-hot Ridge에 넣지 않는다.
이 모델은 제품 사양과 시간 정보로 기준가만 예측하고, 상태·구성품 보정은
``price_estimator``가 순서형 가중치로 마지막에 적용한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np
import pandas as pd

from .product_features import extract_product_features


CATEGORICAL_FEATURES = ("connectivity",)
NUMERIC_FEATURES = (
    "storage_gb",
    "ram_gb",
    "battery_health",
    "size_mm",
    "usage_months",
)
DATE_COLUMNS = ("date", "listed_at", "posted_at")


@dataclass(frozen=True)
class StructuredPriceResult:
    available: bool = False
    predicted_price: int | None = None
    validation_mape: float | None = None
    baseline_mape: float | None = None
    sample_count: int = 0
    used_features: tuple[str, ...] = field(default_factory=tuple)
    reason: str = ""


def _first_column(frame: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    return next((column for column in candidates if column in frame.columns), None)


def _as_number(value: Any) -> float:
    if value is None or value is pd.NA:
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value)
    text = str(value).strip().lower().replace(",", "")
    multiplier = 1024 if "tb" in text else 1
    number = pd.to_numeric("".join(ch for ch in text if ch.isdigit() or ch == "."), errors="coerce")
    return float(number) * multiplier if pd.notna(number) else np.nan


def _feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    features = pd.DataFrame(index=frame.index)
    for column in CATEGORICAL_FEATURES:
        if column in frame.columns:
            values = frame[column].astype("string").str.strip()
            features[column] = values.mask(values.eq(""), pd.NA).fillna("__missing__")
    for column in NUMERIC_FEATURES:
        if column in frame.columns:
            features[column] = frame[column].map(_as_number)

    date_column = _first_column(frame, DATE_COLUMNS)
    if date_column is not None:
        dates = pd.to_datetime(frame[date_column], errors="coerce")
        if dates.notna().mean() >= 0.8 and dates.max() > dates.min():
            features["date_days"] = (dates - dates.min()).dt.total_seconds() / 86_400
    return features


def _useful_columns(features: pd.DataFrame) -> tuple[list[str], list[str]]:
    categorical = [
        column
        for column in CATEGORICAL_FEATURES
        if column in features.columns and features[column].nunique(dropna=False) >= 2
    ]
    numeric = [
        column
        for column in (*NUMERIC_FEATURES, "date_days")
        if column in features.columns
        and features[column].notna().sum() >= 5
        and features[column].nunique(dropna=True) >= 2
    ]
    return categorical, numeric


def _design_matrix(
    train: pd.DataFrame,
    other: pd.DataFrame,
    categorical: list[str],
    numeric: list[str],
) -> tuple[np.ndarray, np.ndarray]:
    train_parts: list[np.ndarray] = [np.ones((len(train), 1))]
    other_parts: list[np.ndarray] = [np.ones((len(other), 1))]

    for column in categorical:
        train_values = train[column].fillna("__missing__").astype(str)
        other_values = other[column].fillna("__missing__").astype(str)
        categories = sorted(train_values.unique().tolist())
        for category in categories:
            train_parts.append((train_values == category).to_numpy(dtype=float)[:, None])
            other_parts.append((other_values == category).to_numpy(dtype=float)[:, None])

    for column in numeric:
        train_values = pd.to_numeric(train[column], errors="coerce")
        median = float(train_values.median()) if train_values.notna().any() else 0.0
        train_values = train_values.fillna(median).to_numpy(dtype=float)
        other_values = pd.to_numeric(other[column], errors="coerce").fillna(median).to_numpy(dtype=float)
        scale = float(np.std(train_values))
        if np.isclose(scale, 0.0):
            scale = 1.0
        train_parts.append(((train_values - median) / scale)[:, None])
        other_parts.append(((other_values - median) / scale)[:, None])
    return np.hstack(train_parts), np.hstack(other_parts)


def _ridge_predict(
    train_features: pd.DataFrame,
    train_prices: np.ndarray,
    target_features: pd.DataFrame,
    categorical: list[str],
    numeric: list[str],
    alpha: float = 1.0,
) -> np.ndarray:
    x_train, x_target = _design_matrix(
        train_features, target_features, categorical, numeric
    )
    penalty = np.eye(x_train.shape[1], dtype=float) * alpha
    penalty[0, 0] = 0.0
    coefficients = np.linalg.pinv(x_train.T @ x_train + penalty) @ (
        x_train.T @ np.log(train_prices)
    )
    return np.exp(x_target @ coefficients)


def _mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - predicted) / actual))


def _baseline_predictions(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    overall = float(train["price"].median())
    grouping = [
        column for column in ("condition", "accessories") if column in train.columns
    ]
    medians: dict[tuple[Any, ...], float] = {}
    counts: dict[tuple[Any, ...], int] = {}
    if grouping:
        grouped = train.groupby(grouping, dropna=False)["price"].agg(["median", "count"])
        for key, row in grouped.iterrows():
            normalized_key = key if isinstance(key, tuple) else (key,)
            medians[normalized_key] = float(row["median"])
            counts[normalized_key] = int(row["count"])

    predictions = []
    for _, row in test.iterrows():
        key = tuple(row.get(column) for column in grouping)
        predictions.append(medians.get(key, overall) if counts.get(key, 0) >= 3 else overall)
    return np.asarray(predictions, dtype=float)


def _user_features(
    options: Mapping[str, Any],
    template: pd.DataFrame,
) -> pd.DataFrame:
    title_features = extract_product_features(options.get("title", ""))
    row: dict[str, Any] = {}
    for column in CATEGORICAL_FEATURES:
        value = options.get(column, title_features.get(column))
        row[column] = "__missing__" if value is None or str(value).strip() == "" else str(value).strip()
    for column in NUMERIC_FEATURES:
        value = options.get(column, title_features.get(column))
        row[column] = _as_number(value)
    if "date_days" in template.columns:
        row["date_days"] = float(pd.to_numeric(template["date_days"], errors="coerce").max())
    return pd.DataFrame([row])


def estimate_structured_price(
    frame: pd.DataFrame,
    user_options: Mapping[str, Any],
    *,
    min_samples: int = 30,
) -> StructuredPriceResult:
    """시간 홀드아웃에서 기준 모델을 통과한 경우에만 Ridge 예측을 반환한다."""

    if not isinstance(frame, pd.DataFrame) or len(frame) < min_samples or "price" not in frame:
        return StructuredPriceResult(
            sample_count=0 if not isinstance(frame, pd.DataFrame) else len(frame),
            reason=f"구조화 모델에는 비교 매물 {min_samples}건 이상이 필요합니다.",
        )
    working = frame.loc[pd.to_numeric(frame["price"], errors="coerce") > 0].copy()
    if len(working) < min_samples:
        return StructuredPriceResult(sample_count=len(working), reason="유효 가격 표본이 부족합니다.")

    features = _feature_frame(working)
    categorical, numeric = _useful_columns(features)
    used = tuple([*categorical, *numeric])
    if len(used) < 2:
        return StructuredPriceResult(
            sample_count=len(working),
            used_features=used,
            reason="가격 차이를 학습할 정형 특성이 부족합니다.",
        )

    date_column = _first_column(working, DATE_COLUMNS)
    if date_column is not None and pd.to_datetime(working[date_column], errors="coerce").notna().mean() >= 0.8:
        order = pd.to_datetime(working[date_column], errors="coerce").sort_values(kind="stable").index
    else:
        order = working.index
    validation_size = max(6, int(round(len(working) * 0.2)))
    split = len(working) - validation_size
    train_index, test_index = order[:split], order[split:]
    if len(train_index) < 20:
        return StructuredPriceResult(sample_count=len(working), used_features=used, reason="검증용 학습 표본이 부족합니다.")

    train_features = features.loc[train_index]
    test_features = features.loc[test_index]
    train_prices = working.loc[train_index, "price"].to_numpy(dtype=float)
    test_prices = working.loc[test_index, "price"].to_numpy(dtype=float)
    validation_prediction = _ridge_predict(
        train_features,
        train_prices,
        test_features,
        categorical,
        numeric,
    )
    baseline_prediction = _baseline_predictions(
        working.loc[train_index], working.loc[test_index]
    )
    validation_mape = _mape(test_prices, validation_prediction)
    baseline_mape = _mape(test_prices, baseline_prediction)
    # 복잡한 후보는 기준 모델보다 최소 2% 상대 개선이 있을 때만 채택한다.
    if not np.isfinite(validation_mape) or validation_mape > min(baseline_mape * 0.98, 0.25):
        return StructuredPriceResult(
            sample_count=len(working),
            validation_mape=validation_mape,
            baseline_mape=baseline_mape,
            used_features=used,
            reason="시간순 검증에서 강건 중앙값 기준 모델보다 안정적이지 않았습니다.",
        )

    target_features = _user_features(user_options, features)
    prediction = float(
        _ridge_predict(
            features,
            working["price"].to_numpy(dtype=float),
            target_features,
            categorical,
            numeric,
        )[0]
    )
    median = float(working["price"].median())
    prediction = float(np.clip(prediction, median * 0.5, median * 1.5))
    return StructuredPriceResult(
        available=True,
        predicted_price=int(round(prediction / 100) * 100),
        validation_mape=validation_mape,
        baseline_mape=baseline_mape,
        sample_count=len(working),
        used_features=used,
        reason="시간순 검증을 통과한 로그 가격 Ridge 예측입니다.",
    )
