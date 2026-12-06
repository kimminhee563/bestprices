"""기능 1·2와 연결할 기능 3의 공개 인터페이스."""

from __future__ import annotations

from typing import Any, Mapping

import pandas as pd

from .depreciation_predictor import ForecastResult, predict_depreciation
from .price_chart import create_price_chart
from .price_estimator import CurrentPriceResult, estimate_current_price


def _safe_int(value: Any, default: int, minimum: int) -> int:
    try:
        return max(int(value), minimum)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _recommendation(forecast: ForecastResult) -> str:
    if not forecast.available:
        return "현재 적정가만 참고할 수 있습니다. " + forecast.reason
    rate = forecast.target_depreciation_rate or 0.0
    if rate >= 5:
        return (
            "가격 하락 추세가 관측됩니다. 구매자는 향후 가격 변화를 고려할 수 있고, "
            "판매자는 현재 시세와 예상 시세를 함께 비교하는 것이 좋습니다."
        )
    if rate <= -5:
        return (
            "최근 데이터에서는 가격 상승 추세가 관측됩니다. 일시적 변동일 수 있으므로 "
            "예측만으로 거래 시기를 확정하지 마세요."
        )
    return "현재와 미래 예상 시세의 차이가 크지 않은 유지 추세입니다."


def _build_explanation(current: CurrentPriceResult, forecast: ForecastResult) -> str:
    if not current.success:
        return "적정가를 산출할 유효한 시장 가격이 없습니다."
    if current.sample_count:
        basis_label = {
            "transaction": "실제 거래가",
            "sold_listing": "판매완료 매물 표시가",
            "listed": "등록가",
        }.get(current.price_basis, "시장가")
        basis_text = (
            f"{basis_label} 매물 {current.sample_count}건의 중앙값 "
            f"{current.market_price:,}원을 기준 시세로 사용했습니다."
        )
    else:
        basis_text = f"기능 2의 집계 시세 {current.market_price:,}원을 기준으로 사용했습니다."
    parts = [basis_text]
    parts.append(
        (
            "상태 {condition:.3f} × 사용 기간 {usage:.3f} × 구성품 {accessories:.3f}의 "
            "보정 가중치를 적용했습니다."
        ).format(**current.weights)
    )
    empirical = [key for key, source in current.weight_sources.items() if source == "empirical_shrunk"]
    if empirical:
        parts.append(f"{', '.join(empirical)} 가중치는 실제 매물 분포와 규칙값을 축소 결합했습니다.")
    if current.estimation_model == "structured_ridge":
        parts.append(
            "용량·메모리·배터리·등록 시점 등 정형 특성을 사용한 로그 가격 Ridge가 "
            "시간순 검증을 통과했으며, 상태와 구성품은 순서형 보정으로 별도 반영했습니다."
        )
    if forecast.available:
        parts.append(f"{forecast.reason} 신뢰도는 {forecast.confidence}입니다.")
    else:
        parts.append(forecast.reason)
    return " ".join(parts)


def _cards(
    current: CurrentPriceResult,
    predicted_price: int | None,
    predicted_range: tuple[int | None, int | None],
) -> list[dict[str, Any]]:
    return [
        {"key": "market_price", "label": "현재 시장 시세", "value": current.market_price},
        {"key": "estimated_price", "label": "맞춤형 적정가", "value": current.estimated_price},
        {
            "key": "recommended_buy_price",
            "label": "권장 구매가",
            "value": current.recommended_buy_price,
        },
        {
            "key": "recommended_sell_price",
            "label": "권장 판매가",
            "value": current.recommended_sell_price,
        },
        {
            "key": "predicted_price",
            "label": "미래 예상가",
            "value": predicted_price,
            "range": {"low": predicted_range[0], "high": predicted_range[1]},
        },
    ]


def run_feature3(
    listings_df: pd.DataFrame | None,
    feature2_result: Mapping[str, Any] | None,
    user_options: Mapping[str, Any] | None,
    history_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """적정가 산정부터 감가 예측, 그래프 생성까지 한 번에 실행한다.

    GUI 담당자는 이 함수의 반환값만 사용하면 된다.
    """

    options = dict(user_options or {})
    current = estimate_current_price(listings_df, options, feature2_result)

    history_source = history_df
    if history_source is None and listings_df is not None:
        history_source = listings_df
    min_months = _safe_int(options.get("min_history_months", 3), 3, 3)
    min_observations = _safe_int(
        options.get("min_history_observations", 6), 6, min_months
    )
    forecast = predict_depreciation(
        history_source,
        months_ahead=options.get("months_ahead", 3),
        model=options.get("model"),
        min_months=min_months,
        min_observations=min_observations,
        min_r2=_safe_float(options.get("min_r2", 0.15), 0.15),
    )

    predicted_price: int | None = None
    predicted_lower: int | None = None
    predicted_upper: int | None = None
    forecast_df = forecast.forecast_df.copy()
    forecast_weights = dict(current.forecast_weights)
    for key in ("condition", "usage", "accessories"):
        if options.get(f"history_matches_{key}", False):
            forecast_weights[key] = 1.0
    if forecast.available:
        combined_weight = (
            forecast_weights["condition"]
            * forecast_weights["usage"]
            * forecast_weights["accessories"]
        )
        predicted_price = int(round(forecast.predicted_market_price * combined_weight / 100) * 100)
        predicted_lower = int(round(forecast.prediction_lower * combined_weight / 100) * 100)
        predicted_upper = int(round(forecast.prediction_upper * combined_weight / 100) * 100)
        forecast_df["estimated_price"] = (
            forecast_df["predicted_market_price"] * combined_weight
        ).round(-2).astype(int)
        forecast_df["estimated_lower"] = (
            forecast_df["prediction_lower"] * combined_weight
        ).round(-2).astype(int)
        forecast_df["estimated_upper"] = (
            forecast_df["prediction_upper"] * combined_weight
        ).round(-2).astype(int)

    figure = create_price_chart(
        forecast.history_df,
        forecast_df,
        confidence=forecast.confidence,
    )
    warnings = [*current.warnings, *forecast.warnings]
    summary = {
        "market_price": current.market_price,
        "estimated_price": current.estimated_price,
        "recommended_buy_price": current.recommended_buy_price,
        "recommended_sell_price": current.recommended_sell_price,
        "fair_price_low": current.fair_price_low,
        "fair_price_high": current.fair_price_high,
        "negotiation_spread": current.negotiation_spread,
    }
    depreciation = {
        "monthly_rate": forecast.monthly_depreciation_rate,
        "monthly_change": forecast.monthly_change,
        "predicted_market_price": forecast.predicted_market_price,
        "predicted_price": predicted_price,
        "target_rate": forecast.target_depreciation_rate,
        "target_date": forecast.target_date,
        "r2": forecast.r2,
        "confidence": forecast.confidence,
        "selected_model": forecast.selected_model,
        "model_label": forecast.model_label,
        "model_scores": forecast.model_scores,
        "cv_mae": forecast.cv_mae,
        "cv_error_rate": forecast.cv_error_rate,
        "prediction_lower": forecast.prediction_lower,
        "prediction_upper": forecast.prediction_upper,
        "predicted_price_lower": predicted_lower,
        "predicted_price_upper": predicted_upper,
        "data_quality_score": forecast.data_quality_score,
        "price_source": forecast.price_source,
    }
    return {
        "summary": summary,
        "weights": current.weights,
        "forecast_weights": forecast_weights,
        "weight_sources": current.weight_sources,
        "model_selection": {
            "current_model": current.estimation_model,
            "current_model_label": (
                "구조화 로그 가격 Ridge"
                if current.estimation_model == "structured_ridge"
                else "강건 중앙값·축소 가중치"
            ),
            "ridge_available": current.structured_model.available,
            "ridge_validation_mape": current.structured_model.validation_mape,
            "baseline_validation_mape": current.structured_model.baseline_mape,
            "ridge_features": list(current.structured_model.used_features),
            "ridge_reason": current.structured_model.reason,
        },
        "depreciation": depreciation,
        "cards": _cards(current, predicted_price, (predicted_lower, predicted_upper)),
        "data_quality": {
            "current_price_score": current.data_quality_score,
            "current_price_label": current.data_quality_label,
            "forecast_score": forecast.data_quality_score,
            "forecast_label": forecast.confidence,
        },
        "listings_df": current.cleaned_listings,
        "history_df": forecast.history_df,
        "forecast_df": forecast_df,
        "figure": figure,
        "explanation": _build_explanation(current, forecast),
        "recommendation": _recommendation(forecast),
        "status": {
            "success": current.success,
            "forecast_available": forecast.available,
            "sample_count": current.sample_count,
            "price_basis": current.price_basis,
            "data_quality_score": current.data_quality_score,
            "data_quality_label": current.data_quality_label,
            "current_model": current.estimation_model,
            "warnings": warnings,
            "forecast_reason": forecast.reason,
        },
    }


def estimate_price(
    product: Mapping[str, Any],
    listings: pd.DataFrame,
    history: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """간단한 공개 래퍼. product 값은 그대로 user_options로 사용한다."""

    return run_feature3(listings, feature2_result=None, user_options=product, history_df=history)
