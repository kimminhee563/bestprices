"""기능2(core/market_summary.py) 테스트. 프로젝트 루트에서 실행: python -m unittest discover tests"""

import unittest
from pathlib import Path

import pandas as pd

from core.data_loader import load_listings
from core.market_summary import calculate_platform_prices, summarize_listings
from core.tag_search import TagSearchEngine

CSV = Path(__file__).resolve().parent.parent / "data" / "synthetic_listings_3000.csv"


class CalculateTest(unittest.TestCase):
    def test_empty(self):
        r = calculate_platform_prices(pd.DataFrame())
        self.assertEqual(r["summary"]["total_count"], 0)
        self.assertEqual(r["by_platform"], {})
        self.assertEqual(r["missing_platforms"], ["당근", "번개장터", "중고나라"])

    def test_price_strings_and_errors(self):
        df = pd.DataFrame([
            {"platform": "당근", "price": "285,000원"}, {"platform": "당근", "price": 500},
            {"platform": "번개장터", "price": "가격문의"}, {"platform": "번개장터", "price": 290000},
            {"platform": "중고나라", "price": 175000},
        ])
        r = calculate_platform_prices(df)
        self.assertEqual(r["excluded"]["invalid"], 2)          # 500원, '가격문의'
        self.assertEqual(r["by_platform"]["당근"]["min"], 285000)
        self.assertEqual(r["cheapest_avg"], "중고나라")
        self.assertEqual(r["small_sample"], ["당근", "번개장터", "중고나라"])

    def test_outlier_removed_only_when_enough_rows(self):
        prices = [100000 + i * 1000 for i in range(12)] + [5000000]
        df = pd.DataFrame({"platform": "당근", "price": prices})
        r = calculate_platform_prices(df)
        self.assertEqual(r["excluded"]["outlier"], 1)
        self.assertLess(r["summary"]["max_price"], 200000)
        few = calculate_platform_prices(df.head(5).assign(price=[1e5, 1.1e5, 1.2e5, 1.3e5, 5e6]))
        self.assertEqual(few["excluded"]["outlier"], 0)        # 10건 미만이면 이상치 제거 안 함

    def test_unlisted_platform_is_kept(self):
        df = pd.DataFrame([{"platform": "기타몰", "price": 99000}, {"platform": "당근", "price": 80000}])
        self.assertIn("기타몰", calculate_platform_prices(df)["by_platform"])

    def test_negative_price_is_invalid_instead_of_becoming_positive(self):
        df = pd.DataFrame([
            {"platform": "당근", "price": "-100,000원"},
            {"platform": "당근", "price": "120,000원"},
        ])
        result = calculate_platform_prices(df)
        self.assertEqual(result["excluded"]["invalid"], 1)
        self.assertEqual(result["summary"]["total_count"], 1)
        self.assertEqual(result["summary"]["min_price"], 120000)

    def test_missing_platform_is_grouped_as_unknown(self):
        df = pd.DataFrame([
            {"platform": None, "price": 100000},
            {"platform": "당근", "price": 120000},
        ])
        result = calculate_platform_prices(df)
        self.assertIn("미상", result["by_platform"])
        self.assertEqual(
            result["summary"]["total_count"],
            sum(row["count"] for row in result["by_platform"].values()),
        )

    def test_nan_category_is_ignored_safely(self):
        df = pd.DataFrame([
            {"platform": "당근", "price": 100000, "category": float("nan")},
            {"platform": "번개장터", "price": 120000, "category": "태블릿"},
        ])
        self.assertEqual(calculate_platform_prices(df)["categories"], ["태블릿"])

    def test_zero_iqr_uses_mad_fallback_for_extreme_value(self):
        df = pd.DataFrame({
            "platform": ["당근"] * 10,
            "price": [100000] * 9 + [5000000],
        })
        result = calculate_platform_prices(df)
        self.assertEqual(result["excluded"]["outlier"], 1)
        self.assertEqual(result["summary"]["max_price"], 100000)


class WithFeature1Test(unittest.TestCase):
    def setUp(self):
        self.engine = TagSearchEngine(load_listings(CSV))

    def test_total_matches_engine_results(self):
        self.engine.search("아이폰 15")
        results = self.engine.results()
        r = summarize_listings(results)
        counted = sum(s["count"] for s in r["by_platform"].values())
        self.assertEqual(counted, r["summary"]["total_count"])
        self.assertLessEqual(counted, len(results))
        self.assertEqual(r["summary"]["min_price"], min(s["min"] for s in r["by_platform"].values()))

    def test_exclude_sold(self):
        self.engine.search("무선 헤드셋")
        results = self.engine.results()
        r = summarize_listings(results, exclude_sold=True)
        self.assertEqual(r["summary"]["total_count"], sum(l.status != "판매완료" for l in results))

    def test_tag_filter_narrows_results(self):
        self.engine.search("무선 헤드셋")
        before = summarize_listings(self.engine.results())["summary"]["total_count"]
        self.engine.toggle_tag("brand", "소니")
        after = summarize_listings(self.engine.results())["summary"]["total_count"]
        self.assertLess(after, before)

    def test_mixed_categories_reported(self):
        self.engine.search("")
        self.assertGreater(len(summarize_listings(self.engine.results())["categories"]), 1)

    def test_no_results(self):
        self.engine.search("없는물건xyz")
        self.assertEqual(summarize_listings(self.engine.results())["summary"]["total_count"], 0)


if __name__ == "__main__":
    unittest.main()
