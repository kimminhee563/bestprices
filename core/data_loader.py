"""CSV 매물 데이터를 읽어 Listing 객체 목록으로 바꾼다.

CSV 형식은 팀 공통 명세를 따른다 (UTF-8, 첫 줄은 열 이름). 열 목록은 아래 CSV_COLUMNS 참고.
brand·color·condition 같은 태그 열이 비어 있으면 제목(title)에서 자동으로 추출한다.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from .tag_rules import extract_tags, normalize, normalize_tag_value

# 팀 공통 CSV 명세: (열 이름, 필수 여부, 설명)
CSV_COLUMNS = (
    ("listing_id", "필수", "매물 고유 ID (예: DG_1024, BJ_8831)"),
    ("platform", "필수", "당근 / 번개장터 / 중고나라"),
    ("item_name", "필수", "검색 품목명 (예: 무선 헤드셋)"),
    ("title", "필수", "매물 게시글 제목"),
    ("price", "필수", "현재 거래 가격 (원 단위 정수)"),
    ("status", "권장", "판매중 / 예약중 / 판매완료"),
    ("past_price", "선택", "날짜가 확인된 과거 표시가. past_date와 함께 사용 (기능3)"),
    ("date", "선택", "현재 매물 등록일, YYYY-MM-DD"),
    ("url", "필수", "원본 게시글 링크"),
    ("brand", "필수", "브랜드 태그 (예: 소니)"),
    ("color", "필수", "색상 태그 (여러 개는 '/' 로 구분: 실버/화이트)"),
    ("condition", "필수", "상태 태그 (미개봉, S급, 사용감있음 …)"),
    ("past_date", "선택", "past_price의 관측 시점, YYYY-MM-DD (기능3)"),
    ("sold_price", "선택", "실제 판매 완료 금액 (기능3)"),
    ("sold_at", "선택", "실제 판매 완료 시점, YYYY-MM-DD (기능3)"),
    # 아래 열은 기존 CSV와 열 순서를 맞추려고 뒤에 둔다
    ("model", "권장", "정확한 모델명. 비어 있으면 제목에서 추출 (기능3 동일 모델 필터)"),
    ("components", "선택", "구성품 태그 (풀박스 / 박스 없음 / 단품)"),
    ("region", "추가", "지역 (예: 경기 수원시 영통구). 기능1 지역 태그용"),
)
FIELD_NAMES = tuple(name for name, _, _ in CSV_COLUMNS)

# 프로그램이 읽기 위해 꼭 있어야 하는 열 (나머지는 없어도 동작)
REQUIRED_COLUMNS = ("platform", "title", "price")

# 값이 있으면 제목에서 추출한 값 대신 쓰는 태그 열
OVERRIDE_TAG_COLUMNS = (
    "category", "brand", "model", "year", "color",
    "condition", "storage", "components", "features", "trade",
)

# 예전 열 이름도 읽을 수 있게
_COLUMN_ALIASES = {"id": "listing_id", "posted_at": "date"}


@dataclass
class Listing:
    """매물 한 건 (CSV 한 줄)."""
    listing_id: str
    platform: str
    title: str
    price: int
    item_name: str = ""
    status: str = "판매중"
    past_price: int | None = None
    past_date: str = ""
    sold_price: int | None = None
    sold_at: str = ""
    date: str = ""                # "YYYY-MM-DD"
    url: str = ""
    region: str = ""
    tags: dict[str, list[str]] = field(default_factory=dict)
    search_text: str = field(default="", repr=False)  # 검색용으로 정규화한 문자열

    def tag_text(self, key: str, empty: str = "-", sep: str = ", ") -> str:
        """화면 표시용: 태그 값을 이어 붙인다."""
        return sep.join(self.tags.get(key, [])) or empty

    def to_record(self) -> dict:
        """CSV 명세와 같은 열 이름의 dict. 기능2·3에 넘길 때 사용."""
        return {
            "listing_id": self.listing_id,
            "platform": self.platform,
            "item_name": self.item_name,
            "title": self.title,
            "price": self.price,
            "status": self.status,
            "past_price": self.past_price,
            "date": self.date,
            "url": self.url,
            "brand": self.tag_text("brand", "", "/"),
            "color": self.tag_text("color", "", "/"),
            "condition": self.tag_text("condition", "", "/"),
            "past_date": self.past_date,
            "sold_price": self.sold_price,
            "sold_at": self.sold_at,
            "model": self.tag_text("model", "", "/"),
            "components": self.tag_text("components", "", "/"),
            "region": self.region,
        }


def to_records(listings: list[Listing]) -> list[dict]:
    return [item.to_record() for item in listings]


def parse_price(value) -> int | None:
    """'150,000원' 같은 문자열에서 부호를 보존해 정수 가격을 읽는다."""
    match = re.search(r"[+-]?\d[\d,]*", str(value if value is not None else "").strip())
    return int(match.group().replace(",", "")) if match else None


def build_listing(row: dict[str, str], index: int) -> Listing | None:
    """CSV 한 줄 → Listing. 제목이나 가격이 없으면 None."""
    title = row.get("title", "")
    price = parse_price(row.get("price"))
    if not title or price is None or price <= 0:
        return None

    tags = extract_tags(title)
    for column in OVERRIDE_TAG_COLUMNS:
        if row.get(column):
            values = normalize_tag_value(column, row[column])
            if values:
                tags[column] = values

    platform = row.get("platform", "")
    status = row.get("status") or "판매중"
    region = row.get("region", "")
    item_name = row.get("item_name", "")
    if item_name and not row.get("category"):
        tags["category"] = [item_name]     # 품목 태그는 CSV의 검색 품목명(item_name)을 그대로 쓴다
    tags["platform"] = [platform] if platform else []
    tags["status"] = [status]
    tags["region"] = [region.split()[0]] if region else []   # "경기 수원시 영통구" → "경기"

    listing = Listing(
        listing_id=row.get("listing_id") or f"row{index}",
        platform=platform,
        title=title,
        price=price,
        item_name=item_name,
        status=status,
        past_price=parse_price(row.get("past_price")),
        past_date=row.get("past_date", ""),
        sold_price=parse_price(row.get("sold_price")),
        sold_at=row.get("sold_at", ""),
        date=row.get("date", ""),
        url=row.get("url", ""),
        region=region,
        tags=tags,
    )
    words = [title, item_name, *(v for values in tags.values() for v in values)]
    listing.search_text = normalize(" ".join(words))
    return listing


def load_listings(path: str | Path) -> list[Listing]:
    """CSV 파일을 읽는다. 제목·가격이 비어 있는 줄은 건너뛴다."""
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = {_COLUMN_ALIASES.get(c.strip(), c.strip()) for c in reader.fieldnames or [] if c}
        missing = [c for c in REQUIRED_COLUMNS if c not in columns]
        if missing:
            raise ValueError(f"CSV에 필요한 열이 없습니다: {', '.join(missing)}")

        listings = []
        for index, raw in enumerate(reader, start=1):
            row = {_COLUMN_ALIASES.get(k.strip(), k.strip()): (v or "").strip() for k, v in raw.items() if k}
            listing = build_listing(row, index)
            if listing:
                listings.append(listing)
    return listings
