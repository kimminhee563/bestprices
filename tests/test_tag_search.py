"""기능1(태그 검색) 테스트. 실행: python -m unittest discover tests"""

import csv
import tempfile
import unittest
from pathlib import Path

from core.data_loader import FIELD_NAMES, load_listings
from core.tag_rules import extract_tags
from core.tag_search import TagSearchEngine

DATA_CSV = Path(__file__).resolve().parent.parent / "data" / "synthetic_listings_3000.csv"


class TagRulesTest(unittest.TestCase):
    def test_extracts_tags_from_title(self):
        tags = extract_tags("[S급] 애플 에어팟 프로2 C타입 흰색 풀박 노캔 택포")
        self.assertEqual(tags["model"], ["에어팟 프로 2"])
        self.assertEqual(tags["brand"], ["애플"])
        self.assertEqual(tags["category"], ["무선 이어폰"])
        self.assertEqual(tags["year"], ["2022년"])
        self.assertEqual(tags["color"], ["화이트"])
        self.assertEqual(tags["condition"], ["S급"])
        self.assertEqual(tags["components"], ["풀박스"])
        self.assertEqual(set(tags["features"]), {"노이즈캔슬링", "C타입"})
        self.assertEqual(tags["trade"], ["택배거래"])

    def test_longer_model_name_wins(self):
        self.assertEqual(extract_tags("아이폰14프로 256GB")["model"], ["아이폰 14 프로"])
        self.assertEqual(extract_tags("아이폰 15 128기가")["model"], ["아이폰 15"])

    def test_bluetooth_is_not_blue(self):
        self.assertEqual(extract_tags("소니 블루투스 헤드폰 WH-1000XM4 블랙")["color"], ["블랙"])

    def test_no_defect_is_not_c_grade(self):
        self.assertEqual(extract_tags("에어팟 4 하자 없음 A급")["condition"], ["A급"])

    def test_storage(self):
        self.assertEqual(extract_tags("아이폰 15 256GB 블루")["storage"], ["256GB"])
        self.assertEqual(extract_tags("맥북 프로 14 M3 1TB")["storage"], ["1TB"])
        self.assertEqual(extract_tags("갤럭시 S24 5G")["storage"], [])

    def test_new_data_title_patterns(self):
        tags = extract_tags("(B급) 아이폰 15 화이트 128GB 배터리성능 94% 본체만 동네 거래 개인매물 8441")
        self.assertEqual(tags["model"], ["아이폰 15"])
        self.assertEqual(tags["storage"], ["128GB"])
        self.assertEqual(tags["battery"], ["90~94%"])
        self.assertEqual(tags["components"], ["단품"])
        self.assertEqual(tags["trade"], ["직거래"])

        mac = extract_tags("맥북 에어 M1 1TB 8GB 그레이 안전결제 가능")
        self.assertEqual((mac["model"], mac["storage"], mac["memory"]), (["맥북 에어 M1"], ["1TB"], ["8GB"]))
        self.assertEqual(mac["trade"], ["안전결제"])

        watch = extract_tags("애플워치 7 블랙 45mm 셀룰러 풀박스")
        self.assertEqual((watch["model"], watch["size"]), (["애플워치 7"], ["45mm"]))
        self.assertEqual(extract_tags("소니 XM5 ANC 실버")["model"], ["소니 WH-1000XM5"])
        self.assertEqual(extract_tags("보스 QC45 베이지")["model"], ["보스 QC45"])

    def test_unknown_title_falls_back_to_keywords(self):
        tags = extract_tags("삼성 블루투스 이어폰 팝니다")
        self.assertEqual(tags["brand"], ["삼성"])
        self.assertEqual(tags["category"], ["무선 이어폰"])
        self.assertEqual(tags["model"], [])


class TagSearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.listings = load_listings(DATA_CSV)

    def setUp(self):
        self.engine = TagSearchEngine(self.listings)

    def test_every_listing_gets_a_model(self):
        missing = [i.title for i in self.listings if not i.tags.get("model")]
        self.assertEqual(missing, [])

    def test_broad_query(self):
        self.engine.search("무선 헤드셋")
        results = self.engine.results()
        self.assertTrue(results)
        for item in results:
            self.assertEqual(item.item_name, "무선 헤드셋")

    def test_query_number_sticks_to_previous_word(self):
        self.engine.search("아이폰 15")
        models = {i.tags["model"][0] for i in self.engine.results()}
        self.assertEqual(models, {"아이폰 15"})

    def test_empty_query_returns_everything(self):
        self.engine.search("")
        self.assertEqual(len(self.engine.results()), len(self.listings))

    def test_or_inside_group_and_between_groups(self):
        self.engine.search("")
        self.engine.toggle_tag("brand", "보스")
        self.engine.toggle_tag("brand", "소니")
        brands = {i.tags["brand"][0] for i in self.engine.results()}
        self.assertEqual(brands, {"보스", "소니"})

        self.engine.toggle_tag("condition", "S급")
        results = self.engine.results()
        self.assertTrue(results)
        for item in results:
            self.assertIn(item.tags["brand"][0], {"보스", "소니"})
            self.assertEqual(item.tags["condition"], ["S급"])

    def test_toggle_twice_removes_tag(self):
        self.engine.search("아이패드")
        before = len(self.engine.results())
        self.engine.toggle_tag("condition", "A급")
        self.engine.toggle_tag("condition", "A급")
        self.assertEqual(len(self.engine.results()), before)
        self.assertEqual(self.engine.selected_tags(), [])

    def test_facet_count_equals_result_after_selecting(self):
        self.engine.search("")
        self.engine.toggle_tag("condition", "A급")
        self.engine.toggle_tag("platform", "당근")
        for key in ("brand", "model", "battery"):
            facet = next(f for f in self.engine.facets() if f.group.key == key)
            for option in facet.options:
                self.engine.toggle_tag(key, option.value)
                self.assertEqual(len(self.engine.results()), option.count, option.value)
                self.engine.toggle_tag(key, option.value)

    def test_price_range_and_sort(self):
        self.engine.search("아이폰")
        self.engine.set_price_range(800000, 500000)  # 거꾸로 넣어도 바로잡힘
        self.engine.set_sort("낮은 가격순")
        prices = [i.price for i in self.engine.results()]
        self.assertTrue(prices)
        self.assertEqual(prices, sorted(prices))
        self.assertTrue(all(500000 <= p <= 800000 for p in prices))

    def test_new_search_resets_filters(self):
        self.engine.search("애플워치")
        self.engine.toggle_tag("condition", "S급")
        self.engine.set_price_range(1, 2)
        self.engine.search("맥북")
        self.assertEqual(self.engine.selected, {})
        self.assertIsNone(self.engine.price_min)


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


class LoaderTest(unittest.TestCase):
    def test_team_schema_columns(self):
        header = [name for name in FIELD_NAMES]
        row = ["DG_1024", "당근", "무선 헤드셋", "소니 WH-1000XM5 블랙 상태 깔끔", "285000", "판매중",
               "320000", "2026-10-15", "https://example.com/a", "소니", "실버/화이트", "사용감있음"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            _write_csv(path, header, [row])
            item = load_listings(path)[0]
        self.assertEqual(item.listing_id, "DG_1024")
        self.assertEqual(item.item_name, "무선 헤드셋")
        self.assertEqual(item.past_price, 320000)
        self.assertEqual(item.date, "2026-10-15")
        self.assertEqual(item.tags["color"], ["실버", "화이트"])   # CSV 값이 제목(블랙)보다 우선
        self.assertEqual(item.tags["condition"], ["B급"])          # "사용감있음" → B급
        self.assertEqual(item.tags["model"], ["소니 WH-1000XM5"])  # 나머지는 제목에서 추출
        record = item.to_record()
        self.assertEqual([k for k in record if k in FIELD_NAMES], list(FIELD_NAMES))
        self.assertEqual(record["color"], "실버/화이트")

    def test_csv_tag_columns_override_title_and_bad_rows_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            _write_csv(path, ["platform", "title", "price", "color", "condition"], [
                ["당근", "에어팟 프로2 화이트", "150,000원", "흰색", "미개봉/S급"],
                ["당근", "가격 없는 글", "", "", ""],
            ])
            listings = load_listings(path)
        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].price, 150000)
        self.assertEqual(listings[0].tags["color"], ["화이트"])
        self.assertEqual(listings[0].tags["condition"], ["미개봉"])   # 상태는 한 개만

    def test_negative_price_row_is_skipped_without_losing_sign(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            _write_csv(path, ["platform", "title", "price"], [
                ["당근", "잘못된 음수 가격", "-100,000원"],
                ["당근", "정상 가격", "120,000원"],
            ])
            listings = load_listings(path)
        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].price, 120000)

    def test_old_column_names_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            _write_csv(path, ["id", "platform", "title", "price", "posted_at"],
                       [["S1", "번개장터", "에어팟 4", "100000", "2026-11-01"]])
            item = load_listings(path)[0]
        self.assertEqual((item.listing_id, item.date), ("S1", "2026-11-01"))


if __name__ == "__main__":
    unittest.main()
