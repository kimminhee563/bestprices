"""매물 제목에서 태그(브랜드·모델·색상 등)를 뽑아내는 규칙 사전.

크롤링으로 모으는 데이터에는 보통 제목·가격·지역 정도만 들어 있다.
그래서 태그 검색에 필요한 정보는 이 파일의 키워드 사전으로 '제목'에서 추출한다.
새 품목이나 표기(별칭)를 추가하고 싶으면 이 파일만 고치면 된다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


def normalize(text: str) -> str:
    """비교용 문자열로 바꾼다: 공백 제거 + 소문자. ("에어팟 프로 2" → "에어팟프로2")"""
    return re.sub(r"\s+", "", str(text)).lower()


# ─────────────────────────────────────────────────────────────
# 1. 모델 사전: 모델을 알면 품목·브랜드·출시연도까지 한 번에 정해진다
# ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class ModelInfo:
    name: str                  # 화면에 보일 대표 모델명
    category: str              # 품목
    brand: str                 # 브랜드
    year: int                  # 출시연도
    aliases: tuple[str, ...]   # 제목에 나올 수 있는 다른 표기들


MODELS: tuple[ModelInfo, ...] = (
    # 무선 이어폰
    ModelInfo("에어팟 프로 2", "무선 이어폰", "애플", 2022, ("에어팟 프로 2세대", "에어팟 프로2", "에어팟프로2", "AirPods Pro 2")),
    ModelInfo("에어팟 4", "무선 이어폰", "애플", 2024, ("에어팟 4세대", "에어팟4")),
    ModelInfo("에어팟 3", "무선 이어폰", "애플", 2021, ("에어팟 3세대", "에어팟3")),
    ModelInfo("갤럭시 버즈3 프로", "무선 이어폰", "삼성", 2024, ("버즈3 프로", "버즈3프로")),
    ModelInfo("갤럭시 버즈2 프로", "무선 이어폰", "삼성", 2022, ("버즈2 프로", "버즈2프로")),
    ModelInfo("소니 WF-1000XM5", "무선 이어폰", "소니", 2023, ("WF-1000XM5", "WF1000XM5")),
    # 무선 헤드폰
    ModelInfo("에어팟 맥스", "무선 헤드폰", "애플", 2020, ("에어팟맥스", "AirPods Max")),
    ModelInfo("소니 WH-1000XM5", "무선 헤드폰", "소니", 2022, ("WH-1000XM5", "WH1000XM5", "소니 XM5", "XM5")),
    ModelInfo("소니 WH-1000XM4", "무선 헤드폰", "소니", 2020, ("WH-1000XM4", "WH1000XM4", "소니 XM4", "XM4")),
    ModelInfo("보스 QC 울트라", "무선 헤드폰", "보스", 2023, ("보스 QC 울트라 헤드폰", "QC 울트라", "Bose QC Ultra")),
    ModelInfo("보스 QC45", "무선 헤드폰", "보스", 2021, ("QC45", "QC 45", "Bose QC45")),
    # 스마트폰
    ModelInfo("아이폰 15", "스마트폰", "애플", 2023, ("아이폰15", "iPhone 15")),
    ModelInfo("아이폰 14 프로", "스마트폰", "애플", 2022, ("아이폰14프로", "iPhone 14 Pro")),
    ModelInfo("아이폰 14", "스마트폰", "애플", 2022, ("아이폰14", "iPhone 14")),
    ModelInfo("아이폰 13", "스마트폰", "애플", 2021, ("아이폰13", "iPhone 13")),
    ModelInfo("갤럭시 S24", "스마트폰", "삼성", 2024, ("갤S24", "S24")),
    ModelInfo("갤럭시 Z 플립5", "스마트폰", "삼성", 2023, ("Z플립5", "플립5")),
    # 노트북
    ModelInfo("맥북 에어 M1", "노트북", "애플", 2020, ("맥북에어 M1", "맥에어 M1")),
    ModelInfo("맥북 에어 M2", "노트북", "애플", 2022, ("맥북에어 M2", "맥에어 M2")),
    ModelInfo("맥북 에어 M3", "노트북", "애플", 2024, ("맥북에어 M3", "맥에어 M3")),
    ModelInfo("맥북 프로 14 M3", "노트북", "애플", 2023, ("맥북프로 14인치 M3", "맥북 프로 M3 14")),
    ModelInfo("LG 그램 16", "노트북", "LG", 2023, ("그램 16", "그램16")),
    ModelInfo("갤럭시북3 프로", "노트북", "삼성", 2023, ("갤북3 프로", "갤럭시북3프로")),
    # 태블릿
    ModelInfo("아이패드 에어 5", "태블릿", "애플", 2022, ("아이패드 에어 5세대", "아이패드 에어5", "아이패드에어5")),
    ModelInfo("아이패드 10세대", "태블릿", "애플", 2022, ("아이패드10세대", "아이패드 10")),
    ModelInfo("아이패드 9세대", "태블릿", "애플", 2021, ("아이패드9세대", "아이패드 9")),
    ModelInfo("갤럭시탭 S9", "태블릿", "삼성", 2023, ("갤탭 S9", "갤탭S9")),
    # 스마트워치
    ModelInfo("애플워치 9", "스마트워치", "애플", 2023, ("애플워치9", "애플워치 시리즈9")),
    ModelInfo("애플워치 8", "스마트워치", "애플", 2022, ("애플워치8", "애플워치 시리즈8")),
    ModelInfo("애플워치 7", "스마트워치", "애플", 2021, ("애플워치7", "애플워치 시리즈7")),
    ModelInfo("갤럭시워치6", "스마트워치", "삼성", 2023, ("갤워치6", "갤럭시 워치6")),
)

# 긴 표기부터 검사해야 "아이폰15프로"가 "아이폰15"로 잘못 잡히지 않는다.
_MODEL_INDEX: list[tuple[str, ModelInfo]] = sorted(
    ((normalize(alias), model) for model in MODELS for alias in (model.name, *model.aliases)),
    key=lambda pair: -len(pair[0]),
)


# ─────────────────────────────────────────────────────────────
# 2. 키워드 사전: (대표값, (제목에 나올 수 있는 표기들...))
#    위에서부터 차례로 검사하므로 순서가 중요하다.
# ─────────────────────────────────────────────────────────────
Rules = tuple[tuple[str, tuple[str, ...]], ...]

# 모델을 못 찾았을 때 쓰는 보조 규칙
CATEGORY_RULES: Rules = (
    ("무선 헤드폰", ("헤드폰", "헤드셋")),
    ("무선 이어폰", ("이어폰", "이어버드", "버즈", "에어팟")),
    ("스마트워치", ("스마트워치", "워치")),
    ("태블릿", ("태블릿", "아이패드", "갤럭시탭", "갤탭")),
    ("노트북", ("노트북", "맥북", "그램", "갤럭시북")),
    ("스마트폰", ("스마트폰", "휴대폰", "아이폰", "갤럭시s", "플립", "폴드")),
)

BRAND_RULES: Rules = (
    ("애플", ("애플", "apple", "아이폰", "아이패드", "맥북", "에어팟")),
    ("삼성", ("삼성", "samsung", "갤럭시")),
    ("소니", ("소니", "sony")),
    ("보스", ("보스", "bose")),
    ("LG", ("lg", "엘지", "그램")),
)

COLOR_RULES: Rules = (
    ("그레이", ("스페이스그레이", "그라파이트", "마블그레이", "차콜", "그레이", "회색")),
    ("블랙", ("스페이스블랙", "오닉스블랙", "블랙", "검정", "검은색", "black")),
    ("네이비", ("미드나이트", "미드나잇", "네이비", "남색")),
    ("화이트", ("화이트", "흰색", "하얀색", "white")),
    ("실버", ("실버", "silver", "은색")),
    ("블루", ("스카이블루", "블루", "파란색", "파랑")),
    ("핑크", ("핑크", "분홍", "pink")),
    ("퍼플", ("딥퍼플", "코발트바이올렛", "라벤더", "퍼플", "보라")),
    ("그린", ("민트", "그린", "초록")),
    ("골드", ("골드", "gold")),
    ("베이지", ("스타라이트", "크림", "베이지")),
    ("옐로", ("옐로", "노란색")),
)

CONDITION_RULES: Rules = (
    ("미개봉", ("미개봉", "새상품", "새제품", "미사용")),
    ("S급", ("s+급", "s급", "거의새것", "거의 새것")),
    ("A급", ("a급", "상태좋", "깨끗")),
    ("B급", ("b급", "생활기스", "사용감")),
    ("C급", ("c급", "하자", "고장", "파손")),
)

COMPONENT_RULES: Rules = (
    ("단품", ("단품", "본체만", "유닛", "왼쪽", "오른쪽", "케이스만")),
    ("박스 없음", ("노박스", "박스없음", "박스x")),
    ("풀박스", ("풀박스", "풀박", "풀구성", "풀셋", "박스포함")),
)

# 아래 두 규칙은 해당하는 값을 '모두' 태그로 붙인다 (여러 개 가능)
FEATURE_RULES: Rules = (
    ("노이즈캔슬링", ("노이즈캔슬링", "노캔", "anc")),
    ("C타입", ("c타입", "usb-c", "타입c")),
    ("라이트닝", ("라이트닝", "8핀")),
    ("무선충전", ("무선충전", "맥세이프")),
    ("자급제", ("자급제", "공기계")),
    ("애플케어", ("애플케어", "애케플")),
    ("Wi-Fi", ("와이파이", "wifi", "wi-fi")),
    ("셀룰러", ("셀룰러", "lte")),
    ("GPS", ("gps",)),
)

TRADE_RULES: Rules = (
    ("택배거래", ("택배", "택포", "무료배송")),
    ("직거래", ("직거래", "직접거래", "동네거래")),
    ("안전결제", ("안전결제", "안전거래")),
)

# 검사 전에 지워야 하는 단어
_COLOR_EXCLUDE = ("블루투스",)                          # "블루투스"가 '블루'로 잡히는 것 방지
_CONDITION_EXCLUDE = ("하자없", "고장없", "파손없")       # "하자 없음"이 'C급'으로 잡히는 것 방지

_STORAGE_GB = re.compile(r"(?<!\d)(32|64|128|256|512)\s*(gb|g|기가)(?![a-z])")
_STORAGE_TB = re.compile(r"(?<!\d)([124])\s*(tb|테라)")
_MEMORY = re.compile(r"(?<!\d)(8|16|24|36)\s*gb(?![a-z])")             # 노트북 램: "512GB 16GB"
_WATCH_SIZE = re.compile(r"(?<!\d)(38|40|41|42|44|45|46|49)\s*mm")      # 애플워치 크기
_BATTERY = re.compile(r"배터리\s*(?:성능|효율)?\s*(\d{2,3})\s*%")         # "배터리성능 94%"

# 배터리 성능 구간 (높은 쪽부터)
BATTERY_LEVELS = ("95% 이상", "90~94%", "85~89%", "85% 미만")


# ─────────────────────────────────────────────────────────────
# 3. 추출 함수
# ─────────────────────────────────────────────────────────────
def _first(text: str, rules: Rules) -> list[str]:
    for value, keywords in rules:
        if any(normalize(k) in text for k in keywords):
            return [value]
    return []


def _every(text: str, rules: Rules) -> list[str]:
    return [value for value, keywords in rules if any(normalize(k) in text for k in keywords)]


def _remove(text: str, words: tuple[str, ...]) -> str:
    for word in words:
        text = text.replace(word, "")
    return text


def match_model(title: str) -> ModelInfo | None:
    text = normalize(title)
    for alias, model in _MODEL_INDEX:
        if alias in text:
            return model
    return None


def extract_storage(title: str) -> list[str]:
    lowered = str(title).lower()
    if m := _STORAGE_TB.search(lowered):
        return [f"{m.group(1)}TB"]
    if m := _STORAGE_GB.search(lowered):
        return [f"{m.group(1)}GB"]
    return []


def extract_memory(title: str) -> list[str]:
    m = _MEMORY.search(str(title).lower())
    return [f"{m.group(1)}GB"] if m else []


def extract_watch_size(title: str) -> list[str]:
    m = _WATCH_SIZE.search(str(title).lower())
    return [f"{m.group(1)}mm"] if m else []


def extract_battery(title: str) -> list[str]:
    m = _BATTERY.search(str(title))
    if not m:
        return []
    percent = int(m.group(1))
    if percent >= 95:
        return [BATTERY_LEVELS[0]]
    if percent >= 90:
        return [BATTERY_LEVELS[1]]
    if percent >= 85:
        return [BATTERY_LEVELS[2]]
    return [BATTERY_LEVELS[3]]


# CSV에 직접 적힌 태그 값을 대표값으로 맞출 때 쓰는 규칙 ("흰색" → "화이트", "사용감있음" → "B급")
_VALUE_RULES: dict[str, Rules] = {
    "category": CATEGORY_RULES,
    "brand": BRAND_RULES,
    "color": COLOR_RULES,
    "condition": CONDITION_RULES,
    "components": COMPONENT_RULES,
    "features": FEATURE_RULES,
    "trade": TRADE_RULES,
}
# 한 매물에 값이 하나만 있어야 하는 그룹 (나머지는 "실버/화이트"처럼 여러 개 허용)
SINGLE_VALUE_KEYS = {"category", "brand", "model", "year", "condition", "components", "storage"}


def normalize_tag_value(key: str, raw: str) -> list[str]:
    """CSV 칸의 값 → 태그 값 목록. ';' 또는 '/'로 여러 값을 적을 수 있다."""
    values: list[str] = []
    for part in re.split(r"[;/]", raw):
        part = part.strip()
        if not part:
            continue
        if key == "year":
            part = part if part.endswith("년") else f"{part}년"
        elif key in _VALUE_RULES:
            matched = _first(_remove(normalize(part), _CONDITION_EXCLUDE), _VALUE_RULES[key])
            part = matched[0] if matched else part
        if part not in values:
            values.append(part)
    return values[:1] if key in SINGLE_VALUE_KEYS else values


def extract_tags(title: str) -> dict[str, list[str]]:
    """제목 한 줄에서 태그 그룹별 값을 뽑는다. 못 찾은 그룹은 빈 리스트."""
    text = normalize(title)
    color_text = _remove(text, _COLOR_EXCLUDE)
    condition_text = _remove(text, _CONDITION_EXCLUDE)

    model = match_model(title)
    return {
        "category": [model.category] if model else _first(text, CATEGORY_RULES),
        "brand": [model.brand] if model else _first(text, BRAND_RULES),
        "model": [model.name] if model else [],
        "year": [f"{model.year}년"] if model else [],
        "color": _first(color_text, COLOR_RULES),
        "condition": _first(condition_text, CONDITION_RULES),
        "storage": extract_storage(title),
        "memory": extract_memory(title),
        "size": extract_watch_size(title),
        "battery": extract_battery(title),
        "components": _first(text, COMPONENT_RULES),
        "features": _every(text, FEATURE_RULES),
        "trade": _every(text, TRADE_RULES),
    }
