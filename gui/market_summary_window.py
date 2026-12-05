"""'시세 종합 보기' 창 (기능2): 플랫폼별 최저·중앙·평균·최고 시세를 카드 · 그래프 · 표로 보여준다.

계산은 core/market_summary.py, 여기서는 보여주기만 한다.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.data_loader import Listing
from core.market_summary import SMALL_SAMPLE, format_krw, summarize_listings
from core.tag_search import TagGroup

from .theme import Colors, font, px
from .widgets import Card, Chip, Divider, FlowFrame, ScrollableFrame

try:  # 그래프용. 없으면 그래프 자리에 안내 문구만 보여준다.
    from matplotlib import font_manager
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    import matplotlib

    _HAS_MPL = True
except ImportError:  # pragma: no cover
    _HAS_MPL = False

_KOREAN_FONTS = ("Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR")
_BAR_COLORS = {"min": "#91A7FF", "avg": Colors.PRIMARY, "max": Colors.RESERVED}
_TABLE_COLUMNS = (
    ("platform", "플랫폼", 130, "w"),
    ("count", "매물 수", 80, "center"),
    ("min", "최저가", 120, "e"),
    ("median", "중앙값", 120, "e"),
    ("avg", "평균가", 120, "e"),
    ("max", "최고가", 120, "e"),
)


# ─────────────────────────────────────────────────────────────
# 그래프
# ─────────────────────────────────────────────────────────────
def _setup_korean_font() -> bool:
    """설치된 한글 글꼴을 찾아 그래프에 적용한다. 못 찾으면 False (영문 라벨로 대체)."""
    available = {f.name for f in font_manager.fontManager.ttflist}
    matplotlib.rcParams["axes.unicode_minus"] = False
    for name in _KOREAN_FONTS:
        if name in available:
            matplotlib.rcParams["font.family"] = name
            return True
    return False


def _man(value: float, korean: bool) -> str:
    """막대 위 금액 라벨: 124000 → '12.4만' (한글 글꼴이 없으면 쉼표 숫자)."""
    if not korean:
        return f"{int(value):,}"
    text = f"{value / 10000:,.1f}"
    return (text[:-2] if text.endswith(".0") else text) + "만"


def draw_platform_chart(fig: "Figure", platform_df, title: str) -> None:
    """플랫폼별 최저/평균/최고가 묶음 막대그래프를 fig 에 그린다."""
    korean = _setup_korean_font()
    fig.clear()
    fig.patch.set_facecolor(Colors.SURFACE)
    ax = fig.add_subplot(111)
    ax.set_facecolor(Colors.SURFACE)

    if platform_df is None or platform_df.empty:
        ax.text(0.5, 0.5, "표시할 시세 데이터가 없어요" if korean else "No price data",
                ha="center", va="center", fontsize=11, color=Colors.MUTED)
        ax.set_axis_off()
        return

    names = platform_df["platform"].astype(str).tolist()
    x = list(range(len(names)))
    width = 0.26
    series = (
        ("min", "최저가" if korean else "Min", -width),
        ("avg", "평균가" if korean else "Avg", 0.0),
        ("max", "최고가" if korean else "Max", width),
    )
    top = 0
    for key, label, shift in series:
        values = platform_df[key].to_numpy()
        bars = ax.bar([i + shift for i in x], values, width, label=label, color=_BAR_COLORS[key])
        top = max(top, int(values.max()))
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, _man(value, korean),
                    ha="center", va="bottom", fontsize=8, color=Colors.SUBTEXT)

    ax.set_title(title if korean else "Platform price comparison", fontsize=11, pad=12, color=Colors.TEXT, loc="left")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=10, color=Colors.TEXT)
    ax.set_ylim(0, top * 1.18)
    ax.yaxis.set_major_formatter(lambda v, _pos: _man(v, korean) if v else "0")
    ax.tick_params(axis="y", labelsize=8, colors=Colors.MUTED, length=0)
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(Colors.BORDER)
    ax.legend(frameon=False, fontsize=9, ncol=3, loc="lower right", bbox_to_anchor=(1.0, 1.0))
    fig.tight_layout()


# ─────────────────────────────────────────────────────────────
# 창
# ─────────────────────────────────────────────────────────────
class MarketSummaryDialog(tk.Toplevel):
    def __init__(
        self, master: tk.Misc, listings: list[Listing], *,
        query: str = "",
        selected: list[tuple[TagGroup, str]] | None = None,
        price_range: tuple[int | None, int | None] = (None, None),
    ):
        super().__init__(master)
        self._listings = listings
        self._exclude_sold = tk.BooleanVar(value=False)

        self.title("시세 종합 보기")
        self.configure(bg=Colors.BG)
        self.transient(master.winfo_toplevel())
        self.geometry(f"{px(960)}x{px(780)}")
        self.minsize(px(820), px(560))

        self._build_header(query, selected or [], price_range)
        self._build_footer()
        self.scroll = ScrollableFrame(self, bg=Colors.BG)
        self.scroll.pack(fill="both", expand=True)
        self._build_body(self.scroll.inner)
        self._render()

        self.bind("<Escape>", lambda _e: self.destroy())
        self._center_on(master.winfo_toplevel())
        self.grab_set()
        self.focus_set()

    # ── 화면 구성 ─────────────────────────────────────
    def _build_header(self, query: str, selected, price_range) -> None:
        header = tk.Frame(self, bg=Colors.SURFACE)
        header.pack(fill="x")
        inner = tk.Frame(header, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(24), pady=(px(16), px(14)))

        tk.Label(
            inner, text=f"'{query}' 어플별 시세 종합" if query else "전체 매물 어플별 시세 종합",
            font=font(14, True), bg=Colors.SURFACE, fg=Colors.TEXT,
        ).pack(anchor="w")
        tk.Label(
            inner, text="기능1에서 걸러진 매물을 기준으로 플랫폼별 시세를 비교해요.",
            font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED,
        ).pack(anchor="w", pady=(px(2), 0))

        low, high = price_range
        if selected or low is not None or high is not None:
            flow = FlowFrame(inner)
            flow.pack(fill="x", pady=(px(10), 0))
            flow.add(tk.Label(flow, text="적용한 조건", font=font(9, True), bg=Colors.SURFACE,
                              fg=Colors.SUBTEXT, pady=px(4)))
            if low is not None or high is not None:
                flow.add(Chip(flow, f"가격: {_won(low)} ~ {_won(high)}", variant="static"))
            for group, value in selected:
                flow.add(Chip(flow, f"{group.label}: {value}", variant="static"))
        Divider(self).pack(fill="x")

    def _build_footer(self) -> None:
        bar = tk.Frame(self, bg=Colors.SURFACE)
        bar.pack(side="bottom", fill="x")
        Divider(bar).pack(fill="x")
        inner = tk.Frame(bar, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(24), pady=px(10))
        tk.Checkbutton(
            inner, text="판매완료 매물 제외 (지금 살 수 있는 가격만 보기)", variable=self._exclude_sold,
            command=self._render, bg=Colors.SURFACE, activebackground=Colors.SURFACE,
            fg=Colors.TEXT, font=font(9), cursor="hand2", bd=0, highlightthickness=0,
        ).pack(side="left")
        ttk.Button(inner, text="닫기", style="Secondary.TButton", command=self.destroy).pack(side="right")

    def _build_body(self, parent: tk.Frame) -> None:
        body = tk.Frame(parent, bg=Colors.BG)
        body.pack(fill="both", expand=True, padx=px(24), pady=px(18))

        self.cards_row = tk.Frame(body, bg=Colors.BG)
        self.cards_row.pack(fill="x")
        for col in range(3):
            self.cards_row.columnconfigure(col, weight=1, uniform="cards")

        self.verdict = tk.Label(
            body, font=font(10, True), bg=Colors.BG, fg=Colors.PRIMARY, anchor="w", justify="left",
        )
        self.verdict.pack(fill="x", pady=(px(14), 0))

        chart_card = Card(body)
        chart_card.pack(fill="x", pady=(px(12), 0))
        if _HAS_MPL:
            self.figure = Figure(figsize=(8, 3.6), dpi=px(100))
            self.chart = FigureCanvasTkAgg(self.figure, master=chart_card)
            self.chart.get_tk_widget().pack(fill="both", expand=True, padx=px(8), pady=px(8))
        else:
            self.figure = self.chart = None
            tk.Label(
                chart_card, text="그래프를 보려면 matplotlib 설치가 필요해요\n(pip install matplotlib)",
                font=font(10), bg=Colors.SURFACE, fg=Colors.MUTED, pady=px(40),
            ).pack()

        table_card = Card(body)
        table_card.pack(fill="x", pady=(px(14), 0))
        self.tree = ttk.Treeview(
            table_card, columns=[c[0] for c in _TABLE_COLUMNS], show="headings", selectmode="none",
        )
        for key, heading, width, anchor in _TABLE_COLUMNS:
            self.tree.heading(key, text=heading, anchor=anchor)
            self.tree.column(key, width=px(width), minwidth=px(60), anchor=anchor, stretch=key != "count")
        self.tree.pack(fill="x", padx=px(1), pady=px(1))
        self.tree.tag_configure("best", foreground=Colors.PRIMARY, font=font(10, True))
        self.tree.tag_configure("missing", foreground=Colors.DISABLED)
        self.tree.tag_configure("total", background=Colors.HEADING, font=font(10, True))

        self.notes = tk.Frame(body, bg=Colors.BG)
        self.notes.pack(fill="x", pady=(px(12), 0))

    # ── 화면 갱신 ─────────────────────────────────────
    def _render(self) -> None:
        result = summarize_listings(self._listings, exclude_sold=self._exclude_sold.get())
        self._render_cards(result)
        self._render_verdict(result)
        if _HAS_MPL:
            draw_platform_chart(self.figure, result["platform_df"], "어플별 최저 · 평균 · 최고 시세 비교")
            self.chart.draw()
        self._render_table(result)
        self._render_notes(result)

    def _render_cards(self, result: dict) -> None:
        for child in self.cards_row.winfo_children():
            child.destroy()
        for col, card_data in enumerate(result["cards"]):
            card = Card(self.cards_row)
            card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else px(10), 0))
            tk.Label(card, text=card_data["title"], font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).pack(
                anchor="w", padx=px(16), pady=(px(14), 0))
            is_avg = card_data["key"] == "avg_price"
            tk.Label(
                card, text=card_data["text"], font=font(17, True), bg=Colors.SURFACE,
                fg=Colors.PRIMARY if is_avg else Colors.TEXT,
            ).pack(anchor="w", padx=px(16), pady=(px(2), 0))
            tk.Label(card, text=card_data["sub"] or " ", font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).pack(
                anchor="w", padx=px(16), pady=(0, px(14)))

    def _render_verdict(self, result: dict) -> None:
        by = result["by_platform"]
        best_avg, best_min = result["cheapest_avg"], result["cheapest_min"]
        if not best_avg:
            self.verdict.configure(text="")
            return
        self.verdict.configure(text=(
            f"평균가가 가장 낮은 곳: {best_avg} ({format_krw(by[best_avg]['avg'])})"
            f"   ·   최저가가 가장 낮은 곳: {best_min} ({format_krw(by[best_min]['min'])})"
        ))

    def _render_table(self, result: dict) -> None:
        self.tree.delete(*self.tree.get_children())
        by = result["by_platform"]
        for platform, stats in by.items():
            mark = " ※" if platform in result["small_sample"] else ""
            tags = ("best",) if platform == result["cheapest_avg"] else ()
            self.tree.insert("", "end", tags=tags, values=(
                platform + mark, f"{stats['count']:,}건", format_krw(stats["min"]), format_krw(stats["median"]),
                format_krw(stats["avg"]), format_krw(stats["max"]),
            ))
        for platform in result["missing_platforms"]:
            self.tree.insert("", "end", tags=("missing",), values=(platform, "0건", "-", "-", "-", "-"))

        summary = result["summary"]
        if summary["total_count"]:
            all_prices = [s for s in by.values()]
            overall_min = min(s["min"] for s in all_prices)
            overall_max = max(s["max"] for s in all_prices)
            self.tree.insert("", "end", tags=("total",), values=(
                "전체", f"{summary['total_count']:,}건", format_krw(overall_min), "-",
                format_krw(summary["avg_price"]), format_krw(overall_max),
            ))
        self.tree.configure(height=max(1, len(self.tree.get_children())))

    def _render_notes(self, result: dict) -> None:
        for child in self.notes.winfo_children():
            child.destroy()

        def note(text: str, color: str = Colors.MUTED, bold: bool = False) -> None:
            tk.Label(
                self.notes, text=text, font=font(9, bold), bg=Colors.BG, fg=color,
                anchor="w", justify="left", wraplength=px(860),
            ).pack(fill="x", pady=px(2))

        if not result["summary"]["total_count"]:
            note("계산할 수 있는 매물이 없어요. 판매완료 제외를 해제하거나 메인 화면에서 조건을 바꿔 보세요.",
                 Colors.RESERVED, True)
            return
        categories = result["categories"]
        if len(categories) > 1:
            note(f"⚠ 서로 다른 품목({', '.join(categories)})이 섞여 있어 평균이 실제 시세와 다를 수 있어요. "
                 "메인 화면에서 '품목'·'모델' 태그로 좁히면 더 정확해요.", Colors.RESERVED, True)
        if result["small_sample"]:
            note(f"※ 매물이 {SMALL_SAMPLE}건 미만인 플랫폼({', '.join(result['small_sample'])})은 참고용이에요.")
        if result["missing_platforms"]:
            note(f"{', '.join(result['missing_platforms'])}에는 조건에 맞는 매물이 없어요.")
        excluded = result["excluded"]
        if excluded["invalid"] or excluded["outlier"]:
            parts = []
            if excluded["invalid"]:
                parts.append(f"가격 오류 {excluded['invalid']}건")
            if excluded["outlier"]:
                parts.append(f"이상치 {excluded['outlier']}건")
            note(f"계산에서 제외한 매물: {', '.join(parts)}")

    def _center_on(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")


def _won(value: int | None) -> str:
    return f"{value:,}원" if value is not None else ""
