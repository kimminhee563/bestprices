"""과거 가격 전처리, 후보 모델 검증 및 미래 시세 범위 예측."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

import numpy as np
import pandas as pd

from .forecast_models import (
    candidate_future_predictions,
    fitted_values,
    predict_future,
    select_forecast_model,
)
from .price_estimator import (
    EXCLUDED_STATUSES,
    _model_match_mask,
    parse_price,
)
from .product_features import enrich_product_features


DATE_COLUMNS = ("date", "sold_at", "transaction_date", "listed_at")
HISTORY_PRICE_COLUMNS = (
    "sold_price",
    "transaction_price",
    "price",
    "current_price",
    "listed_price",
    "sale_price",
)
STATUS_COLUMNS = ("status", "sale_status", "transaction_status")
SOLD_STATUSES = {"sold", "completed", "판매완료", "거래완료", "판매됨"}


@dataclass(frozen=True)
class ForecastResult:
    available: bool
    history_df: pd.DataFrame
    forecast_df: pd.DataFrame
    predicted_market_price: int | None = None
    target_date: str | None = None
    monthly_change: float | None = None
    monthly_depreciation_rate: float | None = None
    target_depreciation_rate: float | None = None
    r2: float | None = None
    confidence: str = "none"
    reason: str = ""
    warnings: list[str] = field(default_factory=list)
    prediction_lower: int | None = None
    prediction_upper: int | None = None
    selected_model: str | None = None
    model_label: str | None = None
    model_scores: dict[str, dict[str, float]] = field(default_factory=dict)
    cv_mae: float | None = None
    cv_error_rate: float | None = None
    data_quality_score: int = 0
    price_source: str = "unknown"


def _first_column(frame: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    return next((column for column in candidates if column in frame.columns), None)


def _normalized_text(value: Any) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", str(value).strip().lower())


def _prepare_history(
    history: pd.DataFrame | None,
    model: str | None = None,
    min_sold_observations: int = 1,
    min_sold_months: int = 1,
) -> tuple[pd.DataFrame, int, str, list[str]]:
    empty = pd.DataFrame(columns=["date", "price", "observations", "change_rate_pct"])
    if history is None or not isinstance(history, pd.DataFrame) or history.empty:
        return empty, 0, "unknown", []

    date_column = _first_column(history, DATE_COLUMNS)
    available_price_columns = [
        column for column in HISTORY_PRICE_COLUMNS if column in history.columns
    ]
    has_past_columns = "past_price" in history.columns and "past_date" in history.columns
    has_paired_past = False
    if has_past_columns:
        raw_past_prices = history["past_price"].map(parse_price)
        raw_past_dates = pd.to_datetime(history["past_date"], errors="coerce")
        has_paired_past = bool(
            (raw_past_prices.notna() & (raw_past_prices > 0) & raw_past_dates.notna()).any()
        )
    if (date_column is None or not available_price_columns) and not has_paired_past:
        return empty, 0, "unknown", []

    base = enrich_product_features(history)
    if base is None:
        return empty, 0, "unknown", []
    warnings: list[str] = []
    if model:
        model_mask = _model_match_mask(base, model)
        if model_mask is not None:
            base = base.loc[model_mask].copy()
        else:
            warnings.append("모델명 열이 없어 다른 제품의 가격 이력 혼입 여부를 검증하지 못했습니다.")

    records: list[pd.DataFrame] = []
    if date_column is not None and available_price_columns:
        primary = base.copy()
        primary["date"] = pd.NaT
        primary["price"] = np.nan
        primary["_history_price_field"] = pd.NA
        for column in available_price_columns:
            # `price`가 입력 열인 경우 위의 표준화 열로 덮어썼으므로 원본 base에서 읽는다.
            candidate = base[column].map(parse_price)
            fill = primary["price"].isna() & candidate.notna() & (candidate > 0)
            preferred_date_column = {
                "sold_price": "sold_at",
                "transaction_price": "transaction_date",
            }.get(column)
            if preferred_date_column not in base.columns:
                preferred_date_column = date_column
            candidate_dates = pd.to_datetime(
                base[preferred_date_column], errors="coerce"
            )
            if preferred_date_column != date_column:
                fallback_dates = pd.to_datetime(base[date_column], errors="coerce")
                candidate_dates = candidate_dates.fillna(fallback_dates)
            primary.loc[fill, "price"] = candidate.loc[fill]
            primary.loc[fill, "date"] = candidate_dates.loc[fill]
            primary.loc[fill, "_history_price_field"] = column
        records.append(primary)

    if has_paired_past:
        parsed_past_price = base["past_price"].map(parse_price)
        parsed_past_date = pd.to_datetime(base["past_date"], errors="coerce")
        paired = parsed_past_price.notna() & (parsed_past_price > 0) & parsed_past_date.notna()
        past = base.loc[paired].copy()
        past["date"] = parsed_past_date.loc[paired]
        past["price"] = parsed_past_price.loc[paired]
        past["_history_price_field"] = "past_price"
        records.append(past)
    if "past_price" in base.columns:
        parsed_past_price = base["past_price"].map(parse_price)
        parsed_past_date = (
            pd.to_datetime(base["past_date"], errors="coerce")
            if "past_date" in base.columns
            else pd.Series(pd.NaT, index=base.index)
        )
        unpaired_count = int(
            (parsed_past_price.notna() & (parsed_past_price > 0) & parsed_past_date.isna()).sum()
        )
    else:
        unpaired_count = 0
    if unpaired_count:
        warnings.append("past_price에 대응하는 past_date가 없어 감가 이력에서 제외했습니다.")

    if not records:
        return empty, 0, "unknown", warnings
    cleaned = pd.concat(records, ignore_index=True)
    cleaned = cleaned.loc[
        cleaned["date"].notna() & cleaned["price"].notna() & (cleaned["price"] > 0)
    ].copy()
    cleaned = cleaned.drop_duplicates(subset=["date", "price"])
    price_source = "listed"
    status_column = _first_column(cleaned, STATUS_COLUMNS)
    if status_column is not None:
        excluded_mask = cleaned[status_column].map(_normalized_text).isin(EXCLUDED_STATUSES)
        if excluded_mask.any():
            warnings.append(f"취소·삭제된 가격 이력 {int(excluded_mask.sum())}건을 제외했습니다.")
            cleaned = cleaned.loc[~excluded_mask].copy()

    transaction_mask = cleaned["_history_price_field"].isin(
        {"sold_price", "transaction_price"}
    )
    transaction = cleaned.loc[transaction_mask].copy()
    transaction_months = (
        transaction["date"].dt.to_period("M").nunique() if not transaction.empty else 0
    )
    if (
        len(transaction) >= min_sold_observations
        and transaction_months >= min_sold_months
    ):
        if len(transaction) < len(cleaned):
            warnings.append(
                f"실제 거래가를 우선하여 기타 가격 이력 {len(cleaned) - len(transaction)}건을 제외했습니다."
            )
        cleaned = transaction
        price_source = "transaction"
    elif status_column is not None:
        sold_mask = cleaned[status_column].map(_normalized_text).isin(SOLD_STATUSES)
        sold = cleaned.loc[sold_mask].copy()
        active = cleaned.loc[~sold_mask].copy()
        sold_months = sold["date"].dt.to_period("M").nunique() if not sold.empty else 0
        if len(sold) >= min_sold_observations and sold_months >= min_sold_months:
            cleaned = sold
            price_source = "sold_listing"
            if not active.empty:
                warnings.append(
                    f"판매완료 매물 표시가를 우선하여 판매 미완료 기록 {len(active)}건을 제외했습니다."
                )
        elif not active.empty and not sold.empty:
            cleaned = active
            warnings.append(
                f"판매완료 이력이 {len(sold)}건으로 부족해 등록가와 섞지 않고 등록 이력만 사용했습니다."
            )
        elif not sold.empty:
            cleaned = sold
            price_source = "sold_listing"
    observation_count = len(cleaned)
    if cleaned.empty:
        return empty, 0, price_source, warnings

    cleaned["month"] = cleaned["date"].dt.to_period("M").dt.to_timestamp()
    monthly = (
        cleaned.groupby("month", as_index=False)
        .agg(price=("price", "median"), observations=("price", "size"))
        .rename(columns={"month": "date"})
        .sort_values("date")
        .reset_index(drop=True)
    )
    monthly["change_rate_pct"] = monthly["price"].pct_change().mul(100)
    return monthly, observation_count, price_source, warnings


def clean_history(
    history: pd.DataFrame | None,
    model: str | None = None,
) -> tuple[pd.DataFrame, int]:
    """공개 호환 함수: 월별 중앙값과 원 관측 수를 반환한다."""

    monthly, observation_count, _, _ = _prepare_history(history, model=model)
    return monthly, observation_count


def _month_offsets(dates: pd.Series) -> np.ndarray:
    first = dates.iloc[0]
    return np.array(
        [(date.year - first.year) * 12 + date.month - first.month for date in dates],
        dtype=float,
    )


def _r2_score(actual: np.ndarray, fitted: np.ndarray | None) -> float | None:
    if fitted is None:
        return None
    residual = float(np.sum((actual - fitted) ** 2))
    total = float(np.sum((actual - actual.mean()) ** 2))
    if np.isclose(total, 0.0):
        return 1.0 if np.isclose(residual, 0.0) else 0.0
    return float(1 - residual / total)


def _missing_month_ratio(monthly: pd.DataFrame) -> float:
    if len(monthly) < 2:
        return 0.0
    offsets = _month_offsets(monthly["date"])
    expected = int(offsets[-1] - offsets[0] + 1)
    return max(0.0, 1 - len(monthly) / max(expected, 1))


def _quality_score(
    month_count: int,
    observation_count: int,
    cv_error_rate: float,
    missing_ratio: float,
    price_source: str,
    extrapolation_ratio: float,
) -> int:
    score = 0.0
    score += 35 * min(month_count / 12, 1.0)
    score += 20 * min(observation_count / 24, 1.0)
    score += 25 * (1 - min(cv_error_rate / 0.20, 1.0))
    score += 10 * (1 - min(missing_ratio, 1.0))
    score += 10 if price_source == "transaction" else 7 if price_source == "sold_listing" else 4
    score -= 15 * min(max(extrapolation_ratio - 1.0, 0.0), 2.0) / 2.0
    return int(round(np.clip(score, 0, 100)))


def _confidence(
    score: int,
    month_count: int,
    price_source: str,
    extrapolation_ratio: float,
) -> str:
    if extrapolation_ratio > 1.0:
        return "low"
    if score >= 80 and month_count >= 12 and price_source == "transaction":
        return "high"
    if score >= 50 and month_count >= 6:
        return "medium"
    return "low"


def _uncertainty_base(
    y: np.ndarray,
    x: np.ndarray,
    slope: float,
    cv_errors: tuple[float, ...],
) -> float:
    absolute_cv = np.abs(np.asarray(cv_errors, dtype=float))
    cv_component = float(np.quantile(absolute_cv, 0.80)) if len(absolute_cv) else 0.0
    if len(y) >= 2:
        innovations = np.diff(y) - slope * np.diff(x)
        center = float(np.median(innovations))
        innovation_component = 1.4826 * float(np.median(np.abs(innovations - center)))
    else:
        innovation_component = 0.0
    minimum = max(float(np.median(y)) * 0.015, 1_000.0)
    return max(cv_component, innovation_component, minimum)


def predict_depreciation(
    history: pd.DataFrame | None,
    months_ahead: int = 3,
    *,
    model: str | None = None,
    min_months: int = 3,
    min_observations: int = 6,
    min_r2: float = 0.15,
    floor_price: int = 1_000,
) -> ForecastResult:
    """시계열 검증으로 모델을 선택하고 미래 시세와 예상 범위를 반환한다."""

    try:
        horizon = int(months_ahead)
    except (TypeError, ValueError):
        horizon = 3
    horizon = min(max(horizon, 1), 24)
    try:
        required_months = max(int(min_months), 3)
    except (TypeError, ValueError):
        required_months = 3
    try:
        required_observations = max(int(min_observations), required_months)
    except (TypeError, ValueError):
        required_observations = max(6, required_months)
    monthly, observation_count, price_source, warnings = _prepare_history(
        history,
        model=model,
        min_sold_observations=required_observations,
        min_sold_months=required_months,
    )

    if len(monthly) < required_months or observation_count < required_observations:
        return ForecastResult(
            available=False,
            history_df=monthly,
            forecast_df=pd.DataFrame(
                columns=[
                    "date",
                    "predicted_market_price",
                    "prediction_lower",
                    "prediction_upper",
                ]
            ),
            price_source=price_source,
            reason=(
                f"예측에는 서로 다른 {required_months}개월 이상, 총 {required_observations}건 이상의 "
                "유효한 가격 기록이 필요합니다."
            ),
            warnings=warnings,
        )

    x = _month_offsets(monthly["date"])
    y = monthly["price"].to_numpy(dtype=float)
    observed_span = max(float(x[-1] - x[0]), 1.0)
    extrapolation_ratio = horizon / observed_span
    min_train_size = 3 if len(y) >= 4 else 2
    selection = select_forecast_model(
        x,
        y,
        min_train_size=min_train_size,
        evaluation_horizon=min(horizon, max(len(y) - min_train_size, 1)),
        forced_model="naive_last" if len(y) < 4 else None,
    )
    extrapolation_adjusted = False
    if extrapolation_ratio > 1.0 and selection.name in {"linear_trend", "robust_trend"}:
        selection = select_forecast_model(
            x,
            y,
            min_train_size=min_train_size,
            evaluation_horizon=min(horizon, max(len(y) - min_train_size, 1)),
            forced_model="damped_trend",
        )
        warnings.append(
            "요청한 예측 기간이 관측 기간보다 길어 장기 추세를 완만하게 만드는 감쇠 모델을 적용했습니다."
        )
        extrapolation_adjusted = True
    fitted = fitted_values(selection, x, y)
    r2 = _r2_score(y, fitted)
    if r2 is not None and r2 < min_r2:
        warnings.append(
            f"학습 데이터 설명력은 낮지만(R²={r2:.2f}), 시계열 검증 결과를 기준으로 예측했습니다."
        )

    last_date = monthly["date"].iloc[-1]
    last_x = int(x[-1])
    latest_price = float(y[-1])
    future_steps = np.arange(1, horizon + 1, dtype=float)
    future_x = last_x + future_steps
    raw_predictions = predict_future(selection, x, y, future_x)
    candidate_predictions = candidate_future_predictions(x, y, future_x)
    candidate_matrix = np.vstack(list(candidate_predictions.values()))
    disagreement = (candidate_matrix.max(axis=0) - candidate_matrix.min(axis=0)) / 2
    predictions = np.maximum(raw_predictions, float(floor_price))
    base_uncertainty = _uncertainty_base(y, x, selection.slope, selection.cv_errors)

    rows = [
        {
            "date": last_date,
            "predicted_market_price": round(latest_price),
            "prediction_lower": round(latest_price),
            "prediction_upper": round(latest_price),
        }
    ]
    for index, (step, prediction) in enumerate(
        zip(future_steps, predictions, strict=True)
    ):
        residual_width = base_uncertainty * np.sqrt(step)
        extrapolation_width = float(np.median(y)) * 0.03 * step / observed_span
        width = max(residual_width, float(disagreement[index]), extrapolation_width)
        rows.append(
            {
                "date": last_date + pd.DateOffset(months=int(step)),
                "predicted_market_price": round(prediction),
                "prediction_lower": round(max(float(floor_price), prediction - width)),
                "prediction_upper": round(max(prediction, prediction + width)),
            }
        )
    forecast = pd.DataFrame(rows)

    if np.any(raw_predictions < floor_price):
        warnings.append("음수 또는 지나치게 낮은 가격을 방지하기 위해 예측 최솟값을 적용했습니다.")

    predicted = int(forecast["predicted_market_price"].iloc[-1])
    lower = int(forecast["prediction_lower"].iloc[-1])
    upper = int(forecast["prediction_upper"].iloc[-1])
    monthly_change = float(selection.slope)
    monthly_depreciation = -monthly_change / latest_price * 100
    target_depreciation = (latest_price - predicted) / latest_price * 100
    missing_ratio = _missing_month_ratio(monthly)
    quality = _quality_score(
        len(monthly),
        observation_count,
        selection.cv_error_rate,
        missing_ratio,
        price_source,
        extrapolation_ratio,
    )
    source_label = {
        "transaction": "실제 거래가",
        "sold_listing": "판매완료 매물 표시가",
        "listed": "등록가",
    }.get(price_source, "가격 이력")

    return ForecastResult(
        available=True,
        history_df=monthly,
        forecast_df=forecast,
        predicted_market_price=predicted,
        prediction_lower=lower,
        prediction_upper=upper,
        target_date=forecast["date"].iloc[-1].date().isoformat(),
        monthly_change=round(monthly_change, 2),
        monthly_depreciation_rate=round(float(monthly_depreciation), 2),
        target_depreciation_rate=round(float(target_depreciation), 2),
        r2=None if r2 is None else round(float(r2), 4),
        confidence=_confidence(quality, len(monthly), price_source, extrapolation_ratio),
        selected_model=selection.name,
        model_label=selection.label,
        model_scores=selection.model_scores,
        cv_mae=selection.cv_mae,
        cv_error_rate=selection.cv_error_rate,
        data_quality_score=quality,
        price_source=price_source,
        reason=(
            (
                f"rolling-origin 검증 후 장기 외삽 위험을 반영해 {selection.label} 모델을 적용했습니다. "
                if extrapolation_adjusted
                else f"rolling-origin 검증에서 {selection.label} 모델을 선택했습니다. "
            )
            + f"검증 MAE는 {selection.cv_mae:,.0f}원이며 {source_label} 기반 예상 시세입니다."
        ),
        warnings=warnings,
    )
