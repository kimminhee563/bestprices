"""현재 시장 시세와 사용자 조건을 이용한 데이터 적응형 적정가 계산."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd

from .product_features import enrich_product_features
from .structured_price_model import StructuredPriceResult, estimate_structured_price


PRICE_COLUMNS = (
    "sold_price",
    "transaction_price",
    "price",
    "current_price",
    "listed_price",
    "sale_price",
)
MODEL_COLUMNS = ("model", "model_name", "item_name", "product_name")
CONDITION_COLUMNS = ("condition", "item_condition", "product_condition")
ACCESSORY_COLUMNS = ("accessories", "accessory_status", "components")
USAGE_COLUMNS = ("usage_months", "used_months", "age_months")
STATUS_COLUMNS = ("status", "sale_status", "transaction_status")
SOLD_STATUSES = {"sold", "completed", "판매완료", "거래완료", "판매됨"}
EXCLUDED_STATUSES = {"cancelled", "canceled", "deleted", "취소", "삭제", "거래파기"}
CONDITION_ORDER = ("unopened", "excellent", "good", "fair", "poor")


@dataclass(frozen=True)
class EstimatorConfig:
    """규칙값은 사전값(prior)이며 데이터가 쌓이면 경험값으로 점차 대체된다."""

    condition_weights: Mapping[str, float] = field(
        default_factory=lambda: {
            "unopened": 1.05,
            "excellent": 1.05,
            "good": 1.00,
            "fair": 0.90,
            "poor": 0.75,
        }
    )
    accessory_weights: Mapping[str, float] = field(
        default_factory=lambda: {"full": 1.00, "partial": 0.95, "body_only": 0.90}
    )
    empirical_shrinkage: float = 5.0
    empirical_weight_min: float = 0.65
    empirical_weight_max: float = 1.20
    min_dynamic_spread: float = 0.04
    max_dynamic_spread: float = 0.12
    buy_ratio: float = 0.95  # use_dynamic_spread=False 호환용
    sell_ratio: float = 1.05
    round_to: int = 100


@dataclass(frozen=True)
class CurrentPriceResult:
    market_price: int | None
    estimated_price: int | None
    recommended_buy_price: int | None
    recommended_sell_price: int | None
    fair_price_low: int | None
    fair_price_high: int | None
    negotiation_spread: float | None
    weights: dict[str, float]
    forecast_weights: dict[str, float]
    weight_sources: dict[str, str]
    sample_count: int
    data_quality_score: int
    data_quality_label: str
    price_basis: str
    cleaned_listings: pd.DataFrame
    warnings: list[str]
    estimation_model: str = "robust_median"
    structured_model: StructuredPriceResult = field(default_factory=StructuredPriceResult)

    @property
    def success(self) -> bool:
        return self.estimated_price is not None


def _first_column(frame: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    return next((column for column in candidates if column in frame.columns), None)


def _normalized_text(value: Any) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", str(value).strip().lower())


def _model_match_mask(frame: pd.DataFrame, model: str) -> pd.Series | None:
    """실제로 요청 모델과 일치하는 가장 구체적인 열을 선택한다."""

    wanted = _normalized_text(model)
    found_column = False
    for column in MODEL_COLUMNS:
        if column not in frame.columns:
            continue
        found_column = True
        mask = frame[column].map(_normalized_text) == wanted
        if mask.any():
            return mask
    if found_column:
        return pd.Series(False, index=frame.index, dtype=bool)
    return None


def parse_price(value: Any) -> float:
    """숫자, '300,000원', '30.5만원' 형태를 원 단위 실수로 변환한다."""

    if value is None or value is pd.NA:
        return np.nan
    if isinstance(value, (float, np.floating)) and np.isnan(value):
        return np.nan
    if isinstance(value, (int, float, np.number)):
        return float(value)

    text = str(value).strip().lower().replace(",", "").replace("₩", "")
    multiplier = 10_000 if "만" in text else 1
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return np.nan
    return float(match.group()) * multiplier


def _mad_filter(frame: pd.DataFrame) -> pd.DataFrame:
    if len(frame) < 8:
        return frame
    median = float(frame["price"].median())
    mad = float(np.median(np.abs(frame["price"] - median)))
    if np.isclose(mad, 0.0):
        return frame
    robust_z = 0.6745 * np.abs(frame["price"] - median) / mad
    return frame.loc[robust_z <= 3.5]


def clean_listings(listings: pd.DataFrame | None, model: str | None = None) -> pd.DataFrame:
    """가격 표준화 후 중복·다른 모델·명백한 오류값·강건 이상치를 제거한다."""

    if listings is None or not isinstance(listings, pd.DataFrame) or listings.empty:
        return pd.DataFrame(columns=["price"])

    cleaned = enrich_product_features(listings)
    if cleaned is None:
        return pd.DataFrame(columns=["price"])
    available_price_columns = [column for column in PRICE_COLUMNS if column in cleaned.columns]
    if not available_price_columns:
        return pd.DataFrame(columns=["price"])

    parsed_price = pd.Series(np.nan, index=cleaned.index, dtype=float)
    price_field = pd.Series(pd.NA, index=cleaned.index, dtype="object")
    for column in available_price_columns:
        candidate = cleaned[column].map(parse_price)
        fill_mask = parsed_price.isna() & candidate.notna() & (candidate > 0)
        parsed_price.loc[fill_mask] = candidate.loc[fill_mask]
        price_field.loc[fill_mask] = column
    cleaned["price"] = parsed_price
    cleaned["_price_field"] = price_field
    cleaned = cleaned.loc[cleaned["price"].notna() & (cleaned["price"] > 0)].copy()

    if model:
        model_mask = _model_match_mask(cleaned, model)
        if model_mask is not None:
            cleaned = cleaned.loc[model_mask].copy()

    if "listing_id" in cleaned.columns:
        platform_column = _first_column(cleaned, ("platform", "source"))
        duplicate_key = (
            [platform_column, "listing_id"] if platform_column else ["listing_id"]
        )
        cleaned = cleaned.drop_duplicates(subset=duplicate_key, keep="last")
    else:
        strong_identity_columns = [
            column
            for column in ("title", "date", "listed_at", "url")
            if column in cleaned.columns
        ]
        if strong_identity_columns:
            context_columns = [
                column for column in ("platform", "model") if column in cleaned.columns
            ]
            cleaned = cleaned.drop_duplicates(
                subset=[*context_columns, *strong_identity_columns, "price"], keep="last"
            )

    # 작은 표본에서는 IQR이 정상적인 상태별 가격 차이까지 지울 수 있다.
    # 먼저 중앙값의 0.2~5배 밖인 명백한 입력 오류만 제거한다.
    if len(cleaned) >= 4:
        median = float(cleaned["price"].median())
        cleaned = cleaned.loc[cleaned["price"].between(median * 0.2, median * 5.0)].copy()

    condition_column = _first_column(cleaned, CONDITION_COLUMNS)
    if condition_column is not None and len(cleaned) >= 8:
        parts = [_mad_filter(group) for _, group in cleaned.groupby(condition_column, dropna=False)]
        cleaned = pd.concat(parts) if parts else cleaned.iloc[0:0]
    else:
        cleaned = _mad_filter(cleaned)
    return cleaned.sort_index().reset_index(drop=True)


def _condition_key(value: Any) -> str | None:
    normalized = _normalized_text(value)
    aliases = {
        "미개봉": "unopened",
        "새상품": "unopened",
        "s급": "excellent",
        "최상": "excellent",
        "excellent": "excellent",
        "상": "good",
        "a급": "good",
        "상태양호": "good",
        "good": "good",
        "중": "fair",
        "b급": "fair",
        "사용감있음": "fair",
        "fair": "fair",
        "하": "poor",
        "c급": "poor",
        "상태불량": "poor",
        "poor": "poor",
    }
    return aliases.get(normalized)


def _accessory_key(value: Any) -> str | None:
    if value is None or value is pd.NA:
        return None
    if isinstance(value, (float, np.floating)) and np.isnan(value):
        return None
    if value is True:
        return "full"
    if value is False:
        return "body_only"
    normalized = _normalized_text(value)
    aliases = {
        "전체": "full",
        "풀박스": "full",
        "full": "full",
        "all": "full",
        "일부누락": "partial",
        "부분": "partial",
        "partial": "partial",
        "박스없음": "partial",   # 기능1 구성품 태그 '박스 없음'
        "노박스": "partial",
        "본체만": "body_only",
        "단품": "body_only",     # 기능1 구성품 태그 '단품'
        "bodyonly": "body_only",
        "none": "body_only",
    }
    return aliases.get(normalized)


def _usage_band(value: Any) -> str | None:
    try:
        months = float(value)
    except (TypeError, ValueError):
        return None
    if months < 0:
        return None
    if months <= 6:
        return "0-6"
    if months <= 12:
        return "7-12"
    if months <= 24:
        return "13-24"
    if months <= 36:
        return "25-36"
    return "37+"


def usage_weight(usage_months: Any) -> float:
    return {
        "0-6": 1.00,
        "7-12": 0.97,
        "13-24": 0.93,
        "25-36": 0.88,
        "37+": 0.82,
    }.get(_usage_band(usage_months), 1.0)


def _round_price(value: float, unit: int) -> int:
    return int(round(value / unit) * unit)


def _fallback_market_price(feature2_result: Mapping[str, Any] | None) -> float | None:
    if not feature2_result:
        return None
    summary = feature2_result.get("summary", feature2_result)
    if not isinstance(summary, Mapping):
        return None
    for key in ("market_price", "median_price", "avg_price", "average_price"):
        value = parse_price(summary.get(key))
        if not np.isnan(value) and value > 0:
            return float(value)
    return None


def _sold_mask(frame: pd.DataFrame) -> pd.Series | None:
    status_column = _first_column(frame, STATUS_COLUMNS)
    if status_column is None:
        return None
    return frame[status_column].map(_normalized_text).isin(SOLD_STATUSES)


def _empirical_weight(
    frame: pd.DataFrame,
    columns: tuple[str, ...],
    normalizer: Callable[[Any], str | None],
    target_key: str | None,
    prior: float,
    config: EstimatorConfig,
) -> tuple[float, str]:
    column = _first_column(frame, columns)
    if target_key is None or column is None or frame.empty:
        return float(prior), "rule"
    normalized = frame[column].map(normalizer)
    target = frame.loc[normalized == target_key, "price"]
    valid_count = int(normalized.notna().sum())
    if len(target) < 2 or valid_count < 4:
        return float(prior), "rule"

    overall_median = float(frame.loc[normalized.notna(), "price"].median())
    observed_ratio = float(target.median()) / overall_median
    observed_ratio = float(
        np.clip(observed_ratio, config.empirical_weight_min, config.empirical_weight_max)
    )
    strength = len(target) / (len(target) + config.empirical_shrinkage)
    weight = strength * observed_ratio + (1 - strength) * prior
    return float(weight), "empirical_shrunk"


def _ordered_condition_weight(
    frame: pd.DataFrame,
    target_key: str | None,
    prior: float,
    config: EstimatorConfig,
) -> tuple[float, str]:
    """데이터 적응형 상태 가중치를 등급 순서가 뒤집히지 않는 범위로 제한한다."""
    weight, source = _empirical_weight(
        frame, CONDITION_COLUMNS, _condition_key, target_key, prior, config
    )
    if source != "empirical_shrunk" or target_key not in CONDITION_ORDER:
        return weight, source

    priors = [float(config.condition_weights.get(key, 1.0)) for key in CONDITION_ORDER]
    index = CONDITION_ORDER.index(target_key)
    upper = (
        config.empirical_weight_max
        if index == 0
        else (priors[index - 1] + priors[index]) / 2
    )
    lower = (
        config.empirical_weight_min
        if index == len(CONDITION_ORDER) - 1
        else (priors[index] + priors[index + 1]) / 2
    )
    return float(np.clip(weight, lower, upper)), source


def _all_match(
    frame: pd.DataFrame,
    columns: tuple[str, ...],
    normalizer: Callable[[Any], str | None],
    target_key: str | None,
) -> bool:
    column = _first_column(frame, columns)
    if target_key is None or column is None or frame.empty:
        return False
    normalized = frame[column].map(normalizer)
    if not normalized.notna().all():
        return False
    values = normalized.unique().tolist()
    return bool(values) and set(values) == {target_key}


def _robust_dispersion(frame: pd.DataFrame, market_price: float | None) -> float:
    if market_price is None or market_price <= 0 or len(frame) < 2:
        return 0.10
    mad = float(np.median(np.abs(frame["price"] - market_price)))
    return float(np.clip(1.4826 * mad / market_price, 0.0, 0.50))


def _data_quality(frame: pd.DataFrame, dispersion: float, price_basis: str) -> tuple[int, str]:
    if frame.empty:
        return (20, "low") if price_basis == "feature2_summary" else (0, "low")
    sample_score = 40 * min(len(frame) / 15, 1.0)
    platform_column = _first_column(frame, ("platform", "source"))
    platforms = frame[platform_column].nunique() if platform_column else 1
    platform_score = 15 * min(platforms / 3, 1.0)

    completeness_parts = []
    for candidates in (CONDITION_COLUMNS, ACCESSORY_COLUMNS, USAGE_COLUMNS):
        column = _first_column(frame, candidates)
        completeness_parts.append(float(frame[column].notna().mean()) if column else 0.0)
    completeness_score = 25 * float(np.mean(completeness_parts))
    dispersion_score = 20 * (1 - min(dispersion / 0.30, 1.0))
    score = int(round(np.clip(sample_score + platform_score + completeness_score + dispersion_score, 0, 100)))
    label = "high" if score >= 80 else "medium" if score >= 50 else "low"
    return score, label


def estimate_current_price(
    listings: pd.DataFrame | None,
    user_options: Mapping[str, Any],
    feature2_result: Mapping[str, Any] | None = None,
    config: EstimatorConfig | None = None,
) -> CurrentPriceResult:
    """시장 데이터에 적응하는 현재 적정가와 협상 범위를 계산한다."""

    config = config or EstimatorConfig()
    warnings: list[str] = []
    prepared = enrich_product_features(listings)
    if (
        user_options.get("model")
        and isinstance(prepared, pd.DataFrame)
        and not prepared.empty
        and _model_match_mask(prepared, str(user_options.get("model"))) is None
    ):
        warnings.append("모델명 열이 없어 다른 제품이 섞였는지 자동 검증하지 못했습니다.")
    cleaned = clean_listings(prepared, model=user_options.get("model"))
    if user_options.get("model") and cleaned.empty and isinstance(prepared, pd.DataFrame):
        warnings.append("요청한 세부 모델과 일치하는 비교 매물을 찾지 못했습니다.")
    status_column = _first_column(cleaned, STATUS_COLUMNS)
    if status_column is not None:
        excluded_mask = cleaned[status_column].map(_normalized_text).isin(EXCLUDED_STATUSES)
        if excluded_mask.any():
            warnings.append(f"취소·삭제된 매물 {int(excluded_mask.sum())}건을 제외했습니다.")
            cleaned = cleaned.loc[~excluded_mask].copy()

    basis = cleaned
    price_basis = "listed"
    sold_mask = _sold_mask(cleaned)
    if sold_mask is not None and sold_mask.any():
        sold_count = int(sold_mask.sum())
        active_count = int((~sold_mask).sum())
        if sold_count >= 3 or active_count == 0:
            basis = cleaned.loc[sold_mask].copy()
            has_transaction_price = (
                "_price_field" in basis.columns
                and basis["_price_field"].isin({"sold_price", "transaction_price"}).all()
            )
            price_basis = "transaction" if has_transaction_price else "sold_listing"
            label = "실제 거래가" if has_transaction_price else "판매완료 매물 표시가"
            warnings.append(f"{label}를 우선하여 기준 시세를 계산했습니다.")
        else:
            basis = cleaned.loc[~sold_mask].copy()
            warnings.append(
                f"판매완료 표본이 {sold_count}건뿐이어서 등록 매물과 섞지 않고 등록가만 사용했습니다."
            )

    if not basis.empty:
        market_price = float(basis["price"].median())
    else:
        market_price = _fallback_market_price(feature2_result)
        if market_price is not None:
            price_basis = "feature2_summary"
            warnings.append("유효한 개별 매물이 없어 기능 2의 집계 시세를 사용했습니다.")

    condition_key = _condition_key(user_options.get("condition"))
    accessory_key = _accessory_key(user_options.get("accessories"))
    condition_prior = config.condition_weights.get(condition_key, 1.0)
    accessory_prior = config.accessory_weights.get(accessory_key, 1.0)
    condition_weight, condition_source = _ordered_condition_weight(
        basis, condition_key, condition_prior, config
    )
    # 상태와 구성품이 함께 움직이는 작은 표본에서 각각의 가격 효과를 학습해 곱하면
    # 동일한 감가를 두 번 반영할 수 있다. 다변량 모델을 도입하기 전까지 상태만 학습한다.
    accessory_weight, accessory_source = float(accessory_prior), "rule"
    period_weight = usage_weight(user_options.get("usage_months"))
    usage_source = "rule"
    forecast_weights = {
        "condition": float(condition_weight),
        "usage": float(period_weight),
        "accessories": float(accessory_weight),
    }

    condition_matched = user_options.get("baseline_matches_condition", False) or _all_match(
        basis, CONDITION_COLUMNS, _condition_key, condition_key
    )
    accessory_matched = user_options.get("baseline_matches_accessories", False) or _all_match(
        basis, ACCESSORY_COLUMNS, _accessory_key, accessory_key
    )
    usage_matched = user_options.get("baseline_matches_usage", False) or _all_match(
        basis, USAGE_COLUMNS, _usage_band, _usage_band(user_options.get("usage_months"))
    )
    if condition_matched:
        condition_weight, condition_source = 1.0, "baseline_matched"
    if accessory_matched:
        accessory_weight, accessory_source = 1.0, "baseline_matched"
    if usage_matched:
        period_weight, usage_source = 1.0, "baseline_matched"

    if user_options.get("condition") is not None and condition_key is None:
        warnings.append("알 수 없는 제품 상태이므로 상태 보정을 적용하지 않았습니다.")
    if user_options.get("accessories") is not None and accessory_key is None:
        warnings.append("알 수 없는 구성품 값이므로 구성품 보정을 적용하지 않았습니다.")

    weights = {
        "condition": float(condition_weight),
        "usage": float(period_weight),
        "accessories": float(accessory_weight),
    }
    weight_sources = {
        "condition": condition_source,
        "usage": usage_source,
        "accessories": accessory_source,
    }
    dispersion = _robust_dispersion(basis, market_price)
    quality_score, quality_label = _data_quality(basis, dispersion, price_basis)

    if market_price is None:
        warnings.append("적정가를 계산할 유효한 가격 데이터가 없습니다.")
        return CurrentPriceResult(
            market_price=None,
            estimated_price=None,
            recommended_buy_price=None,
            recommended_sell_price=None,
            fair_price_low=None,
            fair_price_high=None,
            negotiation_spread=None,
            weights=weights,
            forecast_weights=forecast_weights,
            weight_sources=weight_sources,
            sample_count=0,
            data_quality_score=quality_score,
            data_quality_label=quality_label,
            price_basis=price_basis,
            cleaned_listings=cleaned,
            warnings=warnings,
        )

    structured = estimate_structured_price(basis, user_options)
    estimation_model = "robust_median"
    if structured.available and structured.predicted_price is not None:
        estimation_model = "structured_ridge"
        embedded = set(structured.used_features)
        if "usage_months" in embedded:
            period_weight, usage_source = 1.0, "structured_ridge"
        weights = {
            "condition": float(condition_weight),
            "usage": float(period_weight),
            "accessories": float(accessory_weight),
        }
        weight_sources = {
            "condition": condition_source,
            "usage": usage_source,
            "accessories": accessory_source,
        }
        estimated = structured.predicted_price * np.prod(list(weights.values()))
        warnings.append(
            "시간순 검증을 통과한 구조화 Ridge 기준가에 상태·구성품 순서형 보정을 적용했습니다."
        )
    else:
        estimated = market_price * np.prod(list(weights.values()))
    if user_options.get("use_dynamic_spread", True):
        sample_penalty = 0.02 * max(0.0, (8 - len(basis)) / 8)
        spread = float(
            np.clip(
                config.min_dynamic_spread + 0.5 * dispersion + sample_penalty,
                config.min_dynamic_spread,
                config.max_dynamic_spread,
            )
        )
        buy_ratio, sell_ratio = 1 - spread, 1 + spread
    else:
        buy_ratio, sell_ratio = config.buy_ratio, config.sell_ratio
        spread = max(1 - buy_ratio, sell_ratio - 1)

    uncertainty = float(np.clip(max(spread, dispersion), 0.05, 0.25))
    return CurrentPriceResult(
        market_price=_round_price(market_price, config.round_to),
        estimated_price=_round_price(estimated, config.round_to),
        recommended_buy_price=_round_price(estimated * buy_ratio, config.round_to),
        recommended_sell_price=_round_price(estimated * sell_ratio, config.round_to),
        fair_price_low=_round_price(estimated * (1 - uncertainty), config.round_to),
        fair_price_high=_round_price(estimated * (1 + uncertainty), config.round_to),
        negotiation_spread=round(spread, 4),
        weights=weights,
        forecast_weights=forecast_weights,
        weight_sources=weight_sources,
        sample_count=len(basis),
        data_quality_score=quality_score,
        data_quality_label=quality_label,
        price_basis=price_basis,
        cleaned_listings=cleaned,
        warnings=warnings,
        estimation_model=estimation_model,
        structured_model=structured,
    )
