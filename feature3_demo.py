"""기능 3 단독 실행 데모.

팀 통합 시에는 이 파일 대신 ``feature3.run_feature3`` 함수를 호출하면 된다.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from feature3 import run_feature3


ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="중고 매물 적정가 및 감가 예측")
    parser.add_argument("--condition", default="중", help="최상/상/중/하")
    parser.add_argument("--usage-months", type=int, default=18)
    parser.add_argument("--accessories", default="일부 누락", help="전체/일부 누락/본체만")
    parser.add_argument("--months-ahead", type=int, default=3)
    parser.add_argument("--save-chart", action="store_true")
    args = parser.parse_args()

    listings = pd.read_csv(ROOT / "data" / "listings.csv")
    history = pd.read_csv(ROOT / "data" / "price_history.csv")
    result = run_feature3(
        listings,
        feature2_result=None,
        user_options={
            "model": "WH-1000XM5",
            "condition": args.condition,
            "usage_months": args.usage_months,
            "accessories": args.accessories,
            "months_ahead": args.months_ahead,
        },
        history_df=history,
    )

    print("\n[기능 3 분석 결과]")
    for card in result["cards"]:
        value = card["value"]
        formatted = f"{value:,}원" if value is not None else "데이터 부족"
        print(f"- {card['label']}: {formatted}")
        price_range = card.get("range")
        if price_range and price_range["low"] is not None:
            print(f"  예상 범위: {price_range['low']:,}원 ~ {price_range['high']:,}원")
    model = result["depreciation"].get("model_label")
    if model:
        print(
            f"- 선택 모델: {model} "
            f"(시계열 검증 MAE {result['depreciation']['cv_mae']:,.0f}원)"
        )
    quality = result["data_quality"]
    print(
        f"- 데이터 품질: 현재가 {quality['current_price_score']}점, "
        f"예측 {quality['forecast_score']}점"
    )
    print(f"- 설명: {result['explanation']}")
    print(f"- 안내: {result['recommendation']}")

    if args.save_chart:
        output = ROOT / "price_forecast.png"
        result["figure"].savefig(output, dpi=150)
        print(f"- 그래프 저장: {output}")


if __name__ == "__main__":
    main()
