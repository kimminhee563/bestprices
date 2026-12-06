from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from core.data_loader import load_listings, to_records
from feature3 import run_feature3
from feature3.depreciation_predictor import predict_depreciation
from feature3.price_estimator import clean_listings, estimate_current_price, parse_price
from feature3.price_chart import create_price_chart
from feature3.product_features import enrich_product_features, extract_product_features
from feature3.structured_price_model import estimate_structured_price


def test_parse_price_supports_korean_formats() -> None:
    assert parse_price("300,000원") == 300_000
    assert parse_price("30만원") == 300_000


def test_clean_listings_filters_model_duplicates_and_outlier() -> None:
    frame = pd.DataFrame(
        {
            "listing_id": ["1", "1", "2", "3", "4", "5", "6"],
            "model": ["A", "A", "A", "A", "A", "A", "B"],
            "price": [100_000, 101_000, 102_000, 103_000, 104_000, 9_999_999, 50_000],
        }
    )
    cleaned = clean_listings(frame, model="A")
    assert cleaned["listing_id"].is_unique
    assert cleaned["model"].eq("A").all()
    assert cleaned["price"].max() < 9_999_999


def test_current_price_applies_weights_without_double_discount() -> None:
    listings = pd.DataFrame({"price": [290_000, 300_000, 310_000]})
    result = estimate_current_price(
        listings,
        {"condition": "중", "usage_months": 18, "accessories": "일부 누락"},
    )
    assert result.market_price == 300_000
    assert result.estimated_price == 238_500  # 300000 * 0.90 * 0.93 * 0.95

    matched = estimate_current_price(
        listings,
        {
            "condition": "중",
            "usage_months": 18,
            "accessories": "일부 누락",
            "baseline_matches_condition": True,
        },
    )
    assert matched.weights["condition"] == 1.0
    assert matched.estimated_price > result.estimated_price


def test_forecast_requires_enough_history() -> None:
    short = pd.DataFrame({"date": ["2026-10-01", "2026-11-01"], "price": [310_000, 300_000]})
    result = predict_depreciation(short)
    assert result.available is False
    assert "필요" in result.reason


def test_linear_forecast_returns_expected_direction() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-06-01", periods=6, freq="MS"),
            "price": [360_000, 348_000, 336_000, 324_000, 312_000, 300_000],
        }
    )
    result = predict_depreciation(history, months_ahead=3)
    assert result.available is True
    assert result.predicted_market_price == 264_000
    assert result.monthly_change == -12_000
    assert result.r2 == 1.0


def test_forecast_filters_other_models() -> None:
    history = pd.DataFrame(
        {
            "date": list(pd.date_range("2026-06-01", periods=6, freq="MS")) * 2,
            "model": ["A"] * 6 + ["B"] * 6,
            "price": [360_000, 348_000, 336_000, 324_000, 312_000, 300_000]
            + [900_000, 910_000, 920_000, 930_000, 940_000, 950_000],
        }
    )
    result = predict_depreciation(history, months_ahead=3, model="A")
    assert result.available is True
    assert result.predicted_market_price == 264_000


def test_run_feature3_contract() -> None:
    listings = pd.DataFrame({"price": [290_000, 300_000, 310_000]})
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-06-01", periods=6, freq="MS"),
            "price": [360_000, 348_000, 336_000, 324_000, 312_000, 300_000],
        }
    )
    result = run_feature3(
        listings,
        feature2_result=None,
        user_options={"condition": "상", "usage_months": 6, "accessories": "전체"},
        history_df=history,
    )
    expected = {
        "summary",
        "weights",
        "depreciation",
        "cards",
        "history_df",
        "forecast_df",
        "figure",
        "explanation",
        "recommendation",
        "status",
    }
    assert expected.issubset(result)
    assert result["status"]["success"] is True
    assert result["status"]["forecast_available"] is True


def test_feature1_records_connect_to_feature3_model_filter() -> None:
    sample = load_listings(
        Path(__file__).resolve().parent.parent / "data" / "synthetic_listings_3000.csv"
    )
    xm5 = [
        listing
        for listing in sample
        if listing.tag_text("model") == "소니 WH-1000XM5"
    ]
    records = to_records(xm5)
    assert records and all(record["model"] == "소니 WH-1000XM5" for record in records)
    frame = pd.DataFrame(records)
    result = run_feature3(
        frame,
        feature2_result=None,
        user_options={
            "model": "소니 WH-1000XM5",
            "condition": "A급",
            "usage_months": 12,
            "accessories": "전체",
        },
        history_df=frame,
    )
    assert result["status"]["success"] is True
    assert result["status"]["sample_count"] > 0
    assert result["listings_df"]["model"].eq("소니 WH-1000XM5").all()


def test_constant_market_selects_naive_and_keeps_price() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [300_000] * 6,
        }
    )
    result = predict_depreciation(history, months_ahead=4)
    assert result.available is True
    assert result.selected_model == "naive_last"
    assert result.predicted_market_price == 300_000
    assert result.monthly_change == 0
    assert result.prediction_lower <= 300_000 <= result.prediction_upper


def test_irregular_months_use_calendar_distance() -> None:
    dates = pd.to_datetime(
        ["2026-01-01", "2026-03-01", "2026-06-01", "2026-08-01", "2026-11-01", "2026-12-01"]
    )
    offsets = [0, 2, 5, 7, 10, 11]
    history = pd.DataFrame(
        {"date": dates, "price": [400_000 - 10_000 * month for month in offsets]}
    )
    result = predict_depreciation(history, months_ahead=2)
    assert result.available is True
    assert result.predicted_market_price == 270_000
    assert result.target_date == "2027-02-01"


def test_prediction_range_widens_with_horizon() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=8, freq="MS"),
            "price": [400_000, 386_000, 381_000, 362_000, 359_000, 340_000, 337_000, 321_000],
        }
    )
    result = predict_depreciation(history, months_ahead=6)
    widths = result.forecast_df["prediction_upper"] - result.forecast_df["prediction_lower"]
    assert result.available is True
    assert (widths.diff().dropna() >= 0).all()
    assert (
        result.forecast_df["prediction_lower"]
        <= result.forecast_df["predicted_market_price"]
    ).all()
    assert (
        result.forecast_df["predicted_market_price"]
        <= result.forecast_df["prediction_upper"]
    ).all()


def test_sold_history_is_preferred_over_active_listing_prices() -> None:
    dates = list(pd.date_range("2026-01-01", periods=6, freq="MS"))
    history = pd.DataFrame(
        {
            "date": dates + dates,
            "price": [350_000, 340_000, 330_000, 320_000, 310_000, 300_000] + [900_000] * 6,
            "status": ["판매완료"] * 6 + ["판매중"] * 6,
        }
    )
    result = predict_depreciation(history, months_ahead=3)
    assert result.available is True
    assert result.price_source == "sold_listing"
    assert result.predicted_market_price < 300_000
    assert any("판매 미완료" in warning for warning in result.warnings)


def test_price_floor_and_interval_floor_are_never_negative() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [100_000, 82_000, 64_000, 46_000, 28_000, 10_000],
        }
    )
    result = predict_depreciation(history, months_ahead=12)
    assert result.available is True
    assert (result.forecast_df["predicted_market_price"] >= 1_000).all()
    assert (result.forecast_df["prediction_lower"] >= 1_000).all()
    assert any("최솟값" in warning for warning in result.warnings)


def test_many_observations_in_one_month_are_still_insufficient() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=10, freq="D"),
            "price": [300_000 + index * 1_000 for index in range(10)],
        }
    )
    result = predict_depreciation(history)
    assert result.available is False
    assert len(result.history_df) == 1


def test_forecast_horizon_is_safely_bounded() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [350_000, 340_000, 330_000, 320_000, 310_000, 300_000],
        }
    )
    assert len(predict_depreciation(history, months_ahead=100).forecast_df) == 25
    assert len(predict_depreciation(history, months_ahead=0).forecast_df) == 2
    assert len(predict_depreciation(history, months_ahead="잘못된 값").forecast_df) == 4


def test_long_horizon_uses_damped_model_and_low_confidence() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [350_000, 340_000, 330_000, 320_000, 310_000, 300_000],
        }
    )
    result = predict_depreciation(history, months_ahead=24)
    assert result.selected_model == "damped_trend"
    assert result.confidence == "low"
    assert result.predicted_market_price > 60_000  # 무한 직선 외삽보다 보수적
    assert any("감쇠 모델" in warning for warning in result.warnings)


def test_shock_outlier_produces_conservative_low_confidence_forecast() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=8, freq="MS"),
            "price": [400_000, 390_000, 380_000, 900_000, 360_000, 350_000, 340_000, 330_000],
        }
    )
    first = predict_depreciation(history, months_ahead=3)
    second = predict_depreciation(history, months_ahead=3)
    assert first.selected_model == second.selected_model
    assert first.predicted_market_price == second.predicted_market_price
    assert 250_000 <= first.predicted_market_price <= 400_000
    assert first.confidence == "low"
    assert first.prediction_upper - first.prediction_lower > 100_000


def test_empirical_condition_weight_is_shrunk_toward_rule() -> None:
    listings = pd.DataFrame(
        {
            "price": [200_000, 205_000, 195_000, 200_000, 300_000, 305_000, 295_000, 300_000],
            "condition": ["중"] * 4 + ["상"] * 4,
        }
    )
    result = estimate_current_price(
        listings,
        {"condition": "중", "usage_months": 3, "accessories": "전체"},
    )
    observed_ratio = 200_000 / 250_000
    assert result.weight_sources["condition"] == "empirical_shrunk"
    assert observed_ratio < result.weights["condition"] < 0.90


def test_small_condition_sample_falls_back_to_rule() -> None:
    listings = pd.DataFrame(
        {"price": [200_000, 300_000, 305_000, 295_000], "condition": ["중", "상", "상", "상"]}
    )
    result = estimate_current_price(listings, {"condition": "중"})
    assert result.weights["condition"] == pytest.approx(0.90)
    assert result.weight_sources["condition"] == "rule"


def test_missing_accessory_input_does_not_mean_body_only() -> None:
    listings = pd.DataFrame({"price": [300_000, 305_000, 310_000]})
    result = estimate_current_price(listings, {})
    assert result.weights["accessories"] == 1.0
    assert result.estimated_price == result.market_price


def test_equal_price_rows_without_identifiers_are_not_deduplicated() -> None:
    listings = pd.DataFrame({"price": [300_000, 300_000, 300_000, 300_000]})
    cleaned = clean_listings(listings)
    assert len(cleaned) == 4


def test_weak_platform_model_key_does_not_merge_normal_listings() -> None:
    listings = pd.DataFrame(
        {
            "platform": ["당근", "당근"],
            "model": ["A", "A"],
            "price": [300_000, 300_000],
        }
    )
    assert len(clean_listings(listings)) == 2


def test_listing_id_is_scoped_by_platform() -> None:
    listings = pd.DataFrame(
        {
            "platform": ["당근", "번개장터"],
            "listing_id": ["123", "123"],
            "price": [300_000, 310_000],
        }
    )
    assert len(clean_listings(listings)) == 2


def test_invalid_sold_price_falls_back_to_regular_price() -> None:
    listings = pd.DataFrame({"sold_price": [0, -1], "price": [300_000, 310_000]})
    cleaned = clean_listings(listings)
    assert cleaned["price"].tolist() == [300_000, 310_000]


def test_partial_condition_coverage_is_not_treated_as_baseline_match() -> None:
    listings = pd.DataFrame(
        {"price": [300_000] * 10, "condition": ["중"] + [None] * 9}
    )
    result = estimate_current_price(listings, {"condition": "중"})
    assert result.weights["condition"] == pytest.approx(0.90)
    assert result.weight_sources["condition"] == "rule"


def test_current_and_forecast_adjustments_are_separate() -> None:
    listings = pd.DataFrame(
        {"price": [280_000, 285_000, 290_000], "condition": ["중", "중", "중"]}
    )
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [350_000, 340_000, 330_000, 320_000, 310_000, 300_000],
        }
    )
    result = run_feature3(
        listings,
        None,
        {"condition": "중", "months_ahead": 3},
        history,
    )
    assert result["weights"]["condition"] == 1.0
    assert result["forecast_weights"]["condition"] < 1.0


def test_dynamic_negotiation_spread_reflects_market_dispersion() -> None:
    stable = estimate_current_price(
        pd.DataFrame({"price": [298_000, 299_000, 300_000, 301_000, 302_000]}),
        {},
    )
    volatile = estimate_current_price(
        pd.DataFrame({"price": [200_000, 240_000, 300_000, 360_000, 400_000]}),
        {},
    )
    assert 0.04 <= stable.negotiation_spread <= 0.12
    assert volatile.negotiation_spread > stable.negotiation_spread
    assert volatile.negotiation_spread <= 0.12


def test_feature2_fallback_does_not_claim_individual_samples() -> None:
    result = run_feature3(
        listings_df=pd.DataFrame(),
        feature2_result={"summary": {"avg_price": 300_000}},
        user_options={},
        history_df=None,
    )
    assert result["status"]["success"] is True
    assert result["status"]["sample_count"] == 0
    assert result["status"]["price_basis"] == "feature2_summary"
    assert "비교 매물 0건" not in result["explanation"]


def test_current_price_does_not_mix_tiny_sold_sample_with_active_listings() -> None:
    listings = pd.DataFrame(
        {
            "price": [200_000, 300_000, 305_000, 310_000, 315_000],
            "status": ["판매완료", "판매중", "판매중", "판매중", "판매중"],
        }
    )
    result = estimate_current_price(listings, {})
    assert result.price_basis == "listed"
    assert result.sample_count == 4
    assert result.market_price == 307_500
    assert any("섞지 않고" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(pd.NA, None), ("무료", None), ("0원", 0), ("30.5만원", 305_000)],
)
def test_parse_price_edge_cases(value: object, expected: int | None) -> None:
    parsed = parse_price(value)
    if expected is None:
        assert pd.isna(parsed)
    else:
        assert parsed == expected


def test_title_features_extract_model_and_specs() -> None:
    phone = extract_product_features(
        "(A급) 아이폰 15 화이트 256GB 배터리성능 94% 본체만"
    )
    laptop = extract_product_features(
        "맥북 에어 M2 512GB 16GB 실버 풀박스"
    )
    assert phone["model_name"] == "아이폰 15"
    assert phone["storage_gb"] == 256
    assert phone["battery_health"] == 94
    assert phone["accessories"] == "본체만"
    assert laptop["model_name"] == "맥북 에어 M2"
    assert laptop["storage_gb"] == 512
    assert laptop["ram_gb"] == 16
    assert laptop["accessories"] == "전체"


def test_parsed_model_is_preferred_over_broad_item_name() -> None:
    listings = pd.DataFrame(
        {
            "item_name": ["스마트폰"] * 4,
            "title": [
                "아이폰 14 128GB A급",
                "아이폰 14 256GB A급",
                "아이폰 15 128GB A급",
                "아이폰 15 256GB A급",
            ],
            "price": [500_000, 550_000, 700_000, 750_000],
        }
    )
    cleaned = clean_listings(listings, model="아이폰 15")
    assert len(cleaned) == 2
    assert cleaned["model_name"].eq("아이폰 15").all()
    assert cleaned["price"].median() == 725_000


def test_past_price_without_past_date_is_not_used_as_history() -> None:
    history = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [300_000, 290_000, 280_000, 270_000, 260_000, 250_000],
            "past_price": [900_000] * 6,
        }
    )
    result = predict_depreciation(history, months_ahead=1)
    assert result.available is True
    assert result.history_df["price"].max() == 300_000
    assert any("past_date" in warning for warning in result.warnings)


def test_paired_past_price_can_be_used_as_dated_history() -> None:
    history = pd.DataFrame(
        {
            "past_date": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "past_price": [350_000, 340_000, 330_000, 320_000, 310_000, 300_000],
        }
    )
    result = predict_depreciation(history, months_ahead=1)
    assert result.available is True
    assert len(result.history_df) == 6
    assert result.price_source == "listed"


def test_structured_ridge_is_selected_only_after_time_validation() -> None:
    rows = []
    for index in range(80):
        condition = "A급" if index % 2 == 0 else "B급"
        storage = 128 if index % 4 < 2 else 256
        price = 350_000 + storage * 1_000 - index * 500
        rows.append(
            {
                "date": pd.Timestamp("2026-01-01") + pd.Timedelta(days=index),
                "price": price,
                "condition": condition,
                "storage_gb": storage,
                "accessories": "전체" if index % 3 else "본체만",
            }
        )
    result = estimate_structured_price(
        pd.DataFrame(rows),
        {"condition": "A급", "storage_gb": 256, "accessories": "전체"},
    )
    assert result.available is True
    assert result.validation_mape is not None
    assert result.baseline_mape is not None
    assert result.validation_mape < result.baseline_mape
    assert result.predicted_price is not None
    assert "condition" not in result.used_features
    assert "accessories" not in result.used_features


def test_condition_guardrail_keeps_grade_prices_monotonic() -> None:
    # 관측 데이터가 상식과 반대로 뒤집혀 있어도 사용자 등급별 적정가 순서는 보장한다.
    rows = []
    for condition, price in zip(
        ("미개봉", "S급", "A급", "B급", "C급"),
        (100_000, 200_000, 300_000, 400_000, 500_000),
    ):
        rows.extend({"price": price, "condition": condition} for _ in range(4))
    listings = pd.DataFrame(rows)

    prices = [
        estimate_current_price(
            listings,
            {"condition": condition, "usage_months": 12, "accessories": "전체"},
        ).estimated_price
        for condition in ("미개봉", "S급", "A급", "B급", "C급")
    ]
    assert all(left >= right for left, right in zip(prices, prices[1:]))


def test_all_sample_models_keep_condition_and_accessory_prices_monotonic() -> None:
    data_path = Path(__file__).resolve().parent.parent / "data" / "synthetic_listings_3000.csv"
    records = to_records(load_listings(data_path))
    frame = pd.DataFrame(records)
    models = sorted(frame["model"].dropna().unique())
    assert len(models) == 15

    for model in models:
        model_frame = frame.loc[frame["model"] == model].copy()
        condition_prices = [
            estimate_current_price(
                model_frame,
                {"model": model, "condition": condition, "usage_months": 12, "accessories": "전체"},
            ).estimated_price
            for condition in ("미개봉", "S급", "A급", "B급", "C급")
        ]
        accessory_prices = [
            estimate_current_price(
                model_frame,
                {"model": model, "condition": "A급", "usage_months": 12, "accessories": accessories},
            ).estimated_price
            for accessories in ("전체", "일부 누락", "본체만")
        ]
        assert all(left >= right for left, right in zip(condition_prices, condition_prices[1:])), model
        assert all(left >= right for left, right in zip(accessory_prices, accessory_prices[1:])), model


def test_enrichment_preserves_existing_explicit_model() -> None:
    frame = pd.DataFrame(
        {
            "title": ["아이폰 15 256GB"],
            "model_name": ["사용자 지정 모델"],
        }
    )
    enriched = enrich_product_features(frame)
    assert enriched is not None
    assert enriched.loc[0, "model_name"] == "사용자 지정 모델"


def test_transaction_price_uses_sold_date_instead_of_listing_date() -> None:
    history = pd.DataFrame(
        {
            "date": ["2025-12-01"] * 6,
            "sold_at": pd.date_range("2026-01-01", periods=6, freq="MS"),
            "price": [900_000] * 6,
            "sold_price": [350_000, 340_000, 330_000, 320_000, 310_000, 300_000],
            "status": ["판매완료"] * 6,
        }
    )
    result = predict_depreciation(history, months_ahead=1)
    assert result.available is True
    assert result.price_source == "transaction"
    assert len(result.history_df) == 6
    assert result.history_df["date"].min() == pd.Timestamp("2026-01-01")


def test_loader_preserves_feature3_history_fields(tmp_path: Path) -> None:
    csv_path = tmp_path / "history.csv"
    csv_path.write_text(
        "platform,title,price,past_price,past_date,sold_price,sold_at\n"
        "당근,아이폰 15,700000,750000,2026-01-01,680000,2026-02-01\n",
        encoding="utf-8",
    )
    records = to_records(load_listings(csv_path))
    assert records[0]["past_price"] == 750_000
    assert records[0]["past_date"] == "2026-01-01"
    assert records[0]["sold_price"] == 680_000
    assert records[0]["sold_at"] == "2026-02-01"


def test_feature1_component_tags_map_to_accessory_weights() -> None:
    from feature3.price_estimator import _accessory_key

    assert _accessory_key("단품") == "body_only"
    assert _accessory_key("박스 없음") == "partial"
    assert _accessory_key("풀박스") == "full"


def test_price_chart_uses_lines_without_prediction_band() -> None:
    dates = pd.date_range("2026-09-01", periods=4, freq="MS")
    history = pd.DataFrame({"date": dates, "price": [450_000, 430_000, 410_000, 390_000]})
    forecast = pd.DataFrame(
        {
            "date": pd.date_range("2026-12-01", periods=4, freq="MS"),
            "predicted_market_price": [390_000, 375_000, 360_000, 345_000],
            "prediction_lower": [390_000, 300_000, 270_000, 240_000],
            "prediction_upper": [390_000, 450_000, 480_000, 510_000],
        }
    )
    figure = create_price_chart(history, forecast, confidence="low")
    axis = figure.axes[0]

    assert len(axis.lines) == 2
    assert len(axis.collections) == 0
    assert [line.get_label() for line in axis.lines] == ["관측 시세", "미래 예상 추세"]
    assert any("예측 신뢰도 낮음 · 참고용" in text.get_text() for text in axis.texts)
    figure.clear()
