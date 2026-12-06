"""기능2. 어플별 최저·평균·최고 시세 종합

흐름: 기능1이 걸러준 매물 → 가격 정제(오류·이상치 제거) → 플랫폼별 집계 → 화면(GUI)에 넘길 dict

화면과 무관한 계산만 담았다 (그래프·창은 gui/market_summary_window.py).
기능1과 연결할 때는 summarize_listings(engine.results()) 한 줄이면 된다.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data_loader import Listing, to_records

# 화면에 보여줄 플랫폼 순서 (여기에 없는 플랫폼은 뒤에 이어 붙인다)
PLATFORM_ORDER: tuple[str, ...] = ("당근", "번개장터", "중고나라")

MIN_VALID_PRICE = 1000     # 이 금액 미만은 가격 오류로 보고 제외 (예: 500원 '케이스만' 매물)
IQR_MIN_COUNT = 10         # 매물이 이만큼 이상일 때만 이상치(IQR) 제거를 적용
IQR_MULTIPLIER = 2.5       # 1.5가 일반적이지만 매물이 적을 때 정상 가격까지 잘리지 않도록 넉넉하게
SMALL_SAMPLE = 3           # 플랫폼별 매물이 이보다 적으면 '참고용' 표시
UNKNOWN_PLATFORM = "미상"

_EMPTY_COLUMNS = ["platform", "min", "median", "avg", "max", "count"]


def format_krw(price: int) -> str:
    """312778 → '312,778원'"""
    return f"{int(price):,}원"


# ─────────────────────────────────────────────────────────────
# 1. 가격 정제
# ─────────────────────────────────────────────────────────────
def _clean_with_report(
    df: pd.DataFrame | None,
    min_valid_price: int = MIN_VALID_PRICE,
    iqr_min_count: int = IQR_MIN_COUNT,
    iqr_multiplier: float = IQR_MULTIPLIER,
) -> tuple[pd.DataFrame, int, int]:
    """(정제된 표, 가격 오류로 뺀 건수, 이상치로 뺀 건수)"""
    if df is None or df.empty or "price" not in df.columns:
        return pd.DataFrame(columns=["platform", "price"]), 0, 0

    cleaned = df.copy()
    # '150,000원' 같은 문자열도 숫자로 바꾸되 음수 부호는 보존한다.
    price_text = cleaned["price"].astype("string").str.extract(
        r"([+-]?\d[\d,]*(?:\.\d+)?)", expand=False
    )
    cleaned["price"] = pd.to_numeric(
        price_text.str.replace(",", "", regex=False), errors="coerce"
    )
    cleaned = cleaned[cleaned["price"] >= min_valid_price].copy()
    cleaned["price"] = cleaned["price"].astype(int)
    invalid = len(df) - len(cleaned)

    if "platform" not in cleaned.columns:
        cleaned["platform"] = UNKNOWN_PLATFORM
    else:
        platforms = cleaned["platform"].astype("string").str.strip()
        cleaned["platform"] = platforms.mask(platforms.eq("")).fillna(UNKNOWN_PLATFORM)

    outliers = 0
    if len(cleaned) >= iqr_min_count:
        q1, q3 = cleaned["price"].quantile([0.25, 0.75])
        iqr = q3 - q1
        if iqr > 0:
            low, high = q1 - iqr_multiplier * iqr, q3 + iqr_multiplier * iqr
            kept = cleaned[(cleaned["price"] >= low) & (cleaned["price"] <= high)]
        else:
            median = float(cleaned["price"].median())
            deviation = (cleaned["price"] - median).abs()
            mad = float(deviation.median())
            if mad > 0:
                kept = cleaned[(0.6745 * deviation / mad) <= 3.5]
            elif float(cleaned["price"].eq(median).mean()) >= 0.75:
                kept = cleaned[cleaned["price"].eq(median)]
            else:
                kept = cleaned
        if not kept.empty:
            outliers = len(cleaned) - len(kept)
            cleaned = kept.copy()
    return cleaned, invalid, outliers


def clean_price_data(df: pd.DataFrame | None, **kwargs) -> pd.DataFrame:
    """가격 문자열 정제 → 1,000원 미만 제거 → (매물 10건 이상이면) IQR 이상치 제거."""
    return _clean_with_report(df, **kwargs)[0]


# ─────────────────────────────────────────────────────────────
# 2. 집계
# ─────────────────────────────────────────────────────────────
def _empty_result(platforms: list[str], invalid: int = 0, outliers: int = 0) -> dict:
    summary = {"avg_price": 0, "min_price": 0, "max_price": 0, "total_count": 0}
    return {
        "summary": summary,
        "cards": build_summary_cards(summary),
        "by_platform": {},
        "platform_df": pd.DataFrame(columns=_EMPTY_COLUMNS),
        "missing_platforms": platforms,
        "small_sample": [],
        "cheapest_avg": None,
        "cheapest_min": None,
        "categories": [],
        "excluded": {"invalid": invalid, "outlier": outliers},
    }


def build_summary_cards(summary: dict, min_platform: str = "", max_platform: str = "") -> list[dict]:
    """상단 3개 요약 카드(평균 시세 / 최저가 / 최고가)용 데이터."""
    avg, low, high = (int(summary.get(k, 0)) for k in ("avg_price", "min_price", "max_price"))
    count = int(summary.get("total_count", 0))
    return [
        {"key": "avg_price", "title": "평균 시세", "value": avg, "text": format_krw(avg) if count else "-",
         "sub": f"매물 {count:,}건 기준" if count else ""},
        {"key": "min_price", "title": "최저가", "value": low, "text": format_krw(low) if count else "-",
         "sub": min_platform},
        {"key": "max_price", "title": "최고가", "value": high, "text": format_krw(high) if count else "-",
         "sub": max_platform},
    ]


def calculate_platform_prices(
    df: pd.DataFrame | None,
    platforms: list[str] | tuple[str, ...] | None = None,
    **clean_options,
) -> dict:
    """매물 표(platform, price 열 필수)를 받아 전체·플랫폼별 최저/중앙/평균/최고가를 계산한다.

    반환 dict
      summary          전체 평균·최저·최고·건수
      cards            상단 요약 카드 3개용 데이터
      by_platform      {플랫폼: {min, median, avg, max, count}}  (매물 있는 플랫폼만)
      platform_df      위 내용을 표로 (그래프에 그대로 사용)
      missing_platforms  매물이 하나도 없는 플랫폼 이름들
      small_sample     매물이 SMALL_SAMPLE건 미만이라 참고용인 플랫폼들
      cheapest_avg / cheapest_min  평균가 / 최저가가 가장 낮은 플랫폼 (비교할 플랫폼이 2곳 미만이면 None)
      categories       정제 후 남은 매물의 품목 종류 (category 열이 있을 때)
      excluded         {"invalid": 가격 오류로 뺀 건수, "outlier": 이상치로 뺀 건수}
    """
    order = list(platforms or PLATFORM_ORDER)
    valid, invalid, outliers = _clean_with_report(df, **clean_options)
    if valid.empty:
        return _empty_result(order, invalid, outliers)

    # 지정한 순서에 없는 플랫폼도 빠뜨리지 않는다
    order += sorted(p for p in valid["platform"].unique() if p not in order)

    grouped = valid.groupby("platform")["price"].agg(
        min="min", median="median", avg="mean", max="max", count="count",
    )
    grouped[["median", "avg"]] = grouped[["median", "avg"]].round()
    grouped = grouped.astype(int).reindex([p for p in order if p in grouped.index])
    platform_df = grouped.reset_index()

    prices = valid["price"].to_numpy()
    summary = {
        "avg_price": int(round(np.mean(prices))),
        "min_price": int(np.min(prices)),
        "max_price": int(np.max(prices)),
        "total_count": int(len(valid)),
    }
    cheapest_row = valid.loc[valid["price"].idxmin()]
    priciest_row = valid.loc[valid["price"].idxmax()]

    comparable = len(platform_df) >= 2
    return {
        "summary": summary,
        "cards": build_summary_cards(summary, str(cheapest_row["platform"]), str(priciest_row["platform"])),
        "by_platform": {
            str(r["platform"]): {k: int(r[k]) for k in ("min", "median", "avg", "max", "count")}
            for _, r in platform_df.iterrows()
        },
        "platform_df": platform_df,
        "missing_platforms": [p for p in order if p not in grouped.index],
        "small_sample": [p for p, n in grouped["count"].items() if n < SMALL_SAMPLE],
        "cheapest_avg": str(grouped["avg"].idxmin()) if comparable else None,
        "cheapest_min": str(grouped["min"].idxmin()) if comparable else None,
        "categories": (
            sorted(
                {
                    value
                    for value in valid["category"].dropna().astype(str).str.strip()
                    if value
                }
            )
            if "category" in valid.columns
            else []
        ),
        "excluded": {"invalid": invalid, "outlier": outliers},
    }


# ─────────────────────────────────────────────────────────────
# 3. 기능1 연결부
# ─────────────────────────────────────────────────────────────
def summarize_listings(
    listings: list[Listing],
    *,
    platforms: list[str] | tuple[str, ...] | None = None,
    exclude_sold: bool = False,
) -> dict:
    """기능1의 결과(engine.results())를 그대로 받아 시세를 집계한다.

    exclude_sold=True 이면 '판매완료' 매물을 빼고 계산한다 (지금 살 수 있는 가격만 보고 싶을 때).
    """
    rows = to_records(listings)
    for row, listing in zip(rows, listings):
        row["category"] = listing.tag_text("category", "")      # 여러 품목이 섞였는지 확인용
    df = pd.DataFrame(rows, columns=[*(rows[0].keys() if rows else ["platform", "price"])])
    if exclude_sold and not df.empty:
        df = df[df["status"] != "판매완료"]
    return calculate_platform_prices(df, platforms=platforms)
