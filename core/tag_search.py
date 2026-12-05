"""기능1. 태그 검색 구체화

흐름: 큰 범위로 검색 → 결과에 들어 있는 태그를 그룹별로 보여줌 → 사용자가 태그를 골라 범위를 좁힘

필터 규칙
  · 같은 그룹 안의 태그끼리는 OR  (브랜드: 애플 또는 소니)
  · 다른 그룹끼리는 AND          (브랜드: 애플 그리고 상태: S급)
  · 태그 옆 숫자 = 그 태그를 추가로 고르면 남는 매물 수
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .data_loader import Listing
from .tag_rules import BATTERY_LEVELS, normalize


@dataclass(frozen=True)
class TagGroup:
    key: str               # Listing.tags 의 키
    label: str             # 화면에 보일 이름
    collapsed: bool = False  # 처음에 접어둘지


TAG_GROUPS: tuple[TagGroup, ...] = (
    TagGroup("platform", "플랫폼"),
    TagGroup("category", "품목"),
    TagGroup("brand", "브랜드"),
    TagGroup("model", "모델"),
    TagGroup("condition", "상태"),
    TagGroup("color", "색상"),
    TagGroup("year", "출시연도"),
    TagGroup("storage", "용량"),
    TagGroup("memory", "메모리"),
    TagGroup("size", "크기"),
    TagGroup("battery", "배터리 성능"),
    TagGroup("components", "구성품"),
    TagGroup("features", "특징"),
    TagGroup("trade", "거래방법"),
    TagGroup("status", "거래상태"),
    TagGroup("region", "지역", collapsed=True),
)
GROUP_BY_KEY = {g.key: g for g in TAG_GROUPS}

# 정해진 순서로 보여줄 그룹 (나머지는 매물 수가 많은 순)
_FIXED_ORDER = {
    "platform": ("당근", "번개장터", "중고나라"),
    "condition": ("미개봉", "S급", "A급", "B급", "C급"),
    "status": ("판매중", "예약중", "판매완료"),
    "components": ("풀박스", "박스 없음", "단품"),
    "battery": BATTERY_LEVELS,
}
_NUMERIC_KEYS = {"storage", "memory", "size"}   # 숫자 크기순 (64GB < 256GB < 1TB)

# 검색어 확장: 사용자가 쓴 단어 → 같은 뜻으로 볼 단어들
QUERY_ALIASES: dict[str, tuple[str, ...]] = {
    "헤드셋": ("헤드셋", "헤드폰", "이어폰"),
    "이어폰": ("이어폰", "이어버드", "버즈", "에어팟"),
    "핸드폰": ("스마트폰",),
    "휴대폰": ("스마트폰",),
    "폰": ("스마트폰", "폰"),
    "노트북": ("노트북", "맥북", "그램", "갤럭시북"),
    "태블릿": ("태블릿", "아이패드", "갤럭시탭"),
    "시계": ("스마트워치", "워치"),
    "apple": ("애플",),
    "samsung": ("삼성",),
    "sony": ("소니",),
}

SORT_OPTIONS = ("최신순", "낮은 가격순", "높은 가격순")


@dataclass
class TagOption:
    value: str
    count: int
    selected: bool


@dataclass
class Facet:
    group: TagGroup
    options: list[TagOption]

    @property
    def selected_count(self) -> int:
        return sum(o.selected for o in self.options)


def _query_tokens(query: str) -> list[str]:
    """검색어를 단어로 나눈다. 숫자만 있는 단어는 앞 단어에 붙인다.
    ("아이폰 15" → ["아이폰15"]: '15'만 따로 찾으면 다른 숫자에도 걸리기 때문)"""
    tokens: list[str] = []
    for word in query.split():
        token = normalize(word)
        if tokens and re.fullmatch(r"\d+(세대|gb|tb|mm)?", token):
            tokens[-1] += token
        else:
            tokens.append(token)
    return tokens


def matches_query(listing: Listing, query: str) -> bool:
    """검색어의 모든 단어가 (별칭 포함) 매물 정보 안에 있으면 True. 빈 검색어는 전체."""
    if not query.strip():
        return True
    if normalize(query) in listing.search_text:
        return True
    for token in _query_tokens(query):
        candidates = (token, *(normalize(a) for a in QUERY_ALIASES.get(token, ())))
        if not any(c in listing.search_text for c in candidates):
            return False
    return True


class TagSearchEngine:
    """검색 상태(검색어·선택한 태그·가격 범위·정렬)를 들고 있는 검색기."""

    def __init__(self, listings: list[Listing]):
        self.listings = list(listings)
        self.query = ""
        self.searched = False
        self.selected: dict[str, set[str]] = {}
        self.price_min: int | None = None
        self.price_max: int | None = None
        self.sort_mode = SORT_OPTIONS[0]
        self._base: list[Listing] = []

    # ── 상태 바꾸기 ─────────────────────────────────────
    def search(self, query: str) -> None:
        """새로 검색한다. 이전에 고른 태그·가격 조건은 초기화."""
        self.query = query.strip()
        self.searched = True
        self._base = [l for l in self.listings if matches_query(l, self.query)]
        self.clear_filters()

    def toggle_tag(self, key: str, value: str) -> None:
        chosen = self.selected.setdefault(key, set())
        chosen.symmetric_difference_update({value})
        if not chosen:
            del self.selected[key]

    def clear_filters(self) -> None:
        self.selected.clear()
        self.price_min = self.price_max = None

    def set_price_range(self, low: int | None, high: int | None) -> None:
        if low is not None and high is not None and low > high:
            low, high = high, low
        self.price_min, self.price_max = low, high

    def set_sort(self, mode: str) -> None:
        if mode in SORT_OPTIONS:
            self.sort_mode = mode

    # ── 결과 읽기 ───────────────────────────────────────
    def _passes(self, listing: Listing, skip_group: str | None = None) -> bool:
        if self.price_min is not None and listing.price < self.price_min:
            return False
        if self.price_max is not None and listing.price > self.price_max:
            return False
        for key, chosen in self.selected.items():
            if key != skip_group and not chosen.intersection(listing.tags.get(key, ())):
                return False
        return True

    def results(self) -> list[Listing]:
        """현재 조건에 맞는 매물 (정렬 적용). 기능2·3은 이 목록을 넘겨받으면 된다."""
        found = [l for l in self._base if self._passes(l)]
        if self.sort_mode == "낮은 가격순":
            found.sort(key=lambda l: (l.price, l.listing_id))
        elif self.sort_mode == "높은 가격순":
            found.sort(key=lambda l: (-l.price, l.listing_id))
        else:
            found.sort(key=lambda l: (l.date, l.listing_id), reverse=True)
        return found

    def facets(self) -> list[Facet]:
        """그룹별 태그 목록과 개수. 개수는 '자기 그룹을 뺀 나머지 조건'으로 센다."""
        facets = []
        for group in TAG_GROUPS:
            pool = [l for l in self._base if self._passes(l, skip_group=group.key)]
            counts = Counter(v for l in pool for v in set(l.tags.get(group.key, ())))
            chosen = self.selected.get(group.key, set())
            values = set(counts) | chosen
            if not values:
                continue
            options = [TagOption(v, counts.get(v, 0), v in chosen) for v in values]
            facets.append(Facet(group, _sort_options(group.key, options)))
        return facets

    def selected_tags(self) -> list[tuple[TagGroup, str]]:
        """고른 태그를 그룹 순서대로."""
        return [
            (group, value)
            for group in TAG_GROUPS
            for value in sorted(self.selected.get(group.key, ()))
        ]


def _sort_options(key: str, options: list[TagOption]) -> list[TagOption]:
    if key in _FIXED_ORDER:
        order = {v: i for i, v in enumerate(_FIXED_ORDER[key])}
        return sorted(options, key=lambda o: (order.get(o.value, len(order)), o.value))
    if key == "year":
        return sorted(options, key=lambda o: o.value, reverse=True)
    if key in _NUMERIC_KEYS:
        return sorted(options, key=lambda o: _storage_size(o.value))
    return sorted(options, key=lambda o: (-o.count, o.value))


def _storage_size(text: str) -> int:
    number = int("".join(ch for ch in text if ch.isdigit()) or 0)
    return number * 1024 if text.upper().endswith("TB") else number
