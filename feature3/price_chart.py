"""관측 시세와 미래 예상 시세를 구분해 그리는 최소 그래프."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from matplotlib.font_manager import FontProperties
from matplotlib.figure import Figure


def _korean_font() -> FontProperties | None:
    """Windows에서는 맑은 고딕을 사용해 한글 깨짐을 방지한다."""

    path = Path("C:/Windows/Fonts/malgun.ttf")
    return FontProperties(fname=str(path)) if path.exists() else None


def create_price_chart(
    history_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
    title: str = "중고 시세 추이 및 예측",
    confidence: str | None = None,
) -> Figure:
    font = _korean_font()
    figure = Figure(figsize=(8, 4.5), tight_layout=True)
    axis = figure.subplots()

    if history_df is not None and not history_df.empty:
        axis.plot(
            history_df["date"],
            history_df["price"],
            color="#4f46e5",
            marker="o",
            linewidth=2,
            label="관측 시세",
        )
    if forecast_df is not None and not forecast_df.empty:
        axis.plot(
            forecast_df["date"],
            forecast_df["predicted_market_price"],
            color="#ef4444",
            marker="o",
            linestyle="--",
            linewidth=2,
            label="미래 예상 추세",
        )
        if confidence:
            confidence_label = {"high": "높음", "medium": "보통", "low": "낮음"}.get(
                confidence, confidence
            )
            suffix = " · 참고용" if confidence == "low" else ""
            axis.text(
                0.98,
                0.08,
                f"예측 신뢰도 {confidence_label}{suffix}",
                transform=axis.transAxes,
                ha="right",
                va="bottom",
                color="#6b7280",
                fontsize=9,
                fontproperties=font,
                bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": "#d1d5db"},
            )

    if (history_df is None or history_df.empty) and (forecast_df is None or forecast_df.empty):
        axis.text(
            0.5,
            0.5,
            "표시할 가격 이력이 없습니다.",
            ha="center",
            va="center",
            fontproperties=font,
        )

    axis.set_title(title, fontproperties=font)
    axis.set_xlabel("날짜", fontproperties=font)
    axis.set_ylabel("가격(원)", fontproperties=font)
    axis.grid(alpha=0.25)
    axis.ticklabel_format(style="plain", axis="y")
    if axis.lines:
        axis.legend(prop=font)
    figure.autofmt_xdate()
    return figure
