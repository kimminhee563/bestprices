"""매물 제목에서 기능 3 가격 모델에 필요한 비교 특성을 추출한다."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd


TITLE_COLUMNS = ("title", "product_title", "name")


def _first_column(frame: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    return next((column for column in candidates if column in frame.columns), None)


def _clean_model(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def extract_model_name(title: Any) -> str | None:
    """지원 품목의 세부 모델명을 보수적으로 추출한다.

    세대나 모델 번호가 확인되는 경우에만 값을 반환한다. 단순히 브랜드나
    대분류만 있는 제목을 같은 모델로 잘못 묶지 않기 위함이다.
    """

    text = str(title or "")
    patterns = (
        r"(아이폰\s*(?:1[0-9]|[6-9])(?:\s*(?:프로\s*맥스|프로|플러스|미니))?)",
        r"(갤럭시\s*(?:S|Z\s*(?:플립|폴드)|A)\s*[0-9]{1,3}(?:\s*(?:울트라|플러스|FE))?)",
        r"(맥북\s*(?:에어|프로)\s*M[1-9])",
        r"(애플워치\s*(?:울트라\s*[1-9]?|SE\s*[1-9]?|[1-9][0-9]?))",
        r"(아이패드\s*에어\s*[1-9][0-9]*세대)",
        r"(아이패드\s*프로\s*(?:[0-9]{2}(?:\.[0-9])?|[0-9]{1,2})인치(?:\s*[1-9][0-9]*세대)?)",
        r"(아이패드\s*[1-9][0-9]*세대)",
        r"(소니\s*(?:WH[-\s]?1000)?XM[1-9])",
        r"(보스\s*(?:QC\s*(?:울트라|[0-9]{2})|NC\s*[0-9]{3}))",
        r"(에어팟\s*(?:프로\s*[1-9]?|맥스|[1-9]세대))",
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            model = _clean_model(match.group(1))
            model = re.sub(r"WH[-\s]?1000", "WH-1000", model, flags=re.IGNORECASE)
            return model
    return None


def _number(text: str, pattern: str) -> float:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    return float(match.group(1)) if match else np.nan


def _accessory_status(text: str) -> str | None:
    if "본체만" in text:
        return "본체만"
    if any(token in text for token in ("풀박스", "풀구성", "풀박 판매")):
        return "전체"
    if "박스 포함" in text:
        return "일부 누락"
    return None


def extract_product_features(title: Any) -> dict[str, Any]:
    """제목 한 건을 가격 비교에 사용할 정형 특성으로 변환한다."""

    text = str(title or "")
    storage = _number(text, r"(?<![0-9])(64|128|256|512)\s*GB")
    if re.search(r"(?<![0-9])1\s*TB", text, flags=re.IGNORECASE):
        storage = 1024.0

    # 저장용량 뒤에 나오는 8/16/24/32GB는 노트북 메모리로 취급한다.
    ram = _number(
        text,
        r"(?:(?:64|128|256|512)\s*GB|1\s*TB)\s+(8|16|24|32)\s*GB",
    )
    connectivity = None
    for token, normalized in (
        ("셀룰러", "셀룰러"),
        ("와이파이", "와이파이"),
        ("Wi-Fi", "와이파이"),
        ("GPS", "GPS"),
    ):
        if token.lower() in text.lower():
            connectivity = normalized
            break

    return {
        "model_name": extract_model_name(text),
        "storage_gb": storage,
        "ram_gb": ram,
        "battery_health": _number(text, r"배터리\s*(?:성능|효율)?\s*(\d{2,3})\s*%"),
        "size_mm": _number(text, r"(?<![0-9])(41|42|44|45|46|49)\s*mm"),
        "connectivity": connectivity,
        "accessories": _accessory_status(text),
    }


def enrich_product_features(frame: pd.DataFrame | None) -> pd.DataFrame | None:
    """기존 열을 보존하면서 제목에서 비어 있는 기능 3 특성을 채운다."""

    if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
        return frame.copy() if isinstance(frame, pd.DataFrame) else frame
    title_column = _first_column(frame, TITLE_COLUMNS)
    if title_column is None:
        return frame.copy()

    enriched = frame.copy()
    extracted = pd.DataFrame(
        [extract_product_features(value) for value in enriched[title_column]],
        index=enriched.index,
    )
    for column in extracted.columns:
        if column not in enriched.columns:
            enriched[column] = extracted[column]
            continue
        missing = enriched[column].isna() | enriched[column].astype(str).str.strip().eq("")
        enriched.loc[missing, column] = extracted.loc[missing, column]
    return enriched
