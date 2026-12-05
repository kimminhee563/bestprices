"""메인 화면: 머리글 / 검색창 / 태그 패널 + 검색 결과 / 다음 단계 버튼 / 상태 표시줄."""

from __future__ import annotations

import tkinter as tk
from collections import Counter
from pathlib import Path
from tkinter import messagebox, ttk

from core.data_loader import Listing, to_records  # noqa: F401  (기능2·3 연결 시 사용)
from core.tag_search import TagSearchEngine

from .detail_dialog import DetailDialog
from .market_summary_window import MarketSummaryDialog
from .result_view import ResultView
from .tag_panel import TagPanel
from .theme import Colors, font, init_scaling, px, setup_styles
from .widgets import Card, Chip, Divider, PlaceholderEntry
from .market_summary_window import MarketSummaryDialog

APP_NAME = "누가누가저렴한가"
MAX_SUGGESTIONS = 6   # 추천 검색어: 데이터에 많은 검색 품목명(item_name) 순


class MainWindow:
    def __init__(self, root: tk.Tk, engine: TagSearchEngine, data_path: Path):
        self.root = root
        self.engine = engine
        self.data_path = data_path

        init_scaling(root)
        setup_styles(root)
        root.title(f"{APP_NAME} - 중고 시세 비교")
        root.configure(bg=Colors.BG)
        root.geometry(f"{px(1280)}x{px(800)}")
        root.minsize(px(1040), px(640))

        self._build_header()
        self._build_statusbar()
        self._build_search()
        self._build_body()
        self.refresh()

    # ── 화면 구성 ─────────────────────────────────────
    def _build_header(self) -> None:
        header = tk.Frame(self.root, bg=Colors.SURFACE)
        header.pack(fill="x")
        inner = tk.Frame(header, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(28), pady=(px(14), px(12)))
        tk.Label(inner, text=APP_NAME, font=font(18, True), bg=Colors.SURFACE, fg=Colors.PRIMARY).pack(side="left")
        tk.Label(
            inner, text="여러 중고거래 플랫폼 매물을 한곳에서 비교해요", font=font(10),
            bg=Colors.SURFACE, fg=Colors.MUTED,
        ).pack(side="left", padx=(px(12), 0), pady=(px(6), 0))

        platforms = sorted({l.platform for l in self.engine.listings if l.platform})
        tk.Label(
            inner, text=f"매물 {len(self.engine.listings):,}건 · {' / '.join(platforms)}",
            font=font(9, True), bg=Colors.PRIMARY_SOFT, fg=Colors.PRIMARY, padx=px(10), pady=px(3),
        ).pack(side="right")
        Divider(self.root).pack(fill="x")

    def _build_search(self) -> None:
        wrap = tk.Frame(self.root, bg=Colors.BG)
        wrap.pack(fill="x", padx=px(24), pady=(px(18), px(14)))
        card = Card(wrap)
        card.pack(fill="x")
        inner = tk.Frame(card, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(22), pady=px(18))

        tk.Label(
            inner, text="어떤 물건의 시세가 궁금하세요?", font=font(12, True), bg=Colors.SURFACE, fg=Colors.TEXT,
        ).pack(anchor="w")

        row = tk.Frame(inner, bg=Colors.SURFACE)
        row.pack(fill="x", pady=(px(10), 0))
        self.search_entry = PlaceholderEntry(
            row, "품목을 입력하세요   예) 무선 헤드셋, 아이폰 15, 맥북 에어", style="Search.TEntry", font=font(12),
        )
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind("<Return>", lambda _e: self.on_search())
        ttk.Button(row, text="검색 실행", style="Primary.TButton", command=self.on_search).pack(
            side="left", fill="y", padx=(px(10), 0))

        suggest = tk.Frame(inner, bg=Colors.SURFACE)
        suggest.pack(anchor="w", pady=(px(12), 0))
        tk.Label(suggest, text="추천 검색어", font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).pack(
            side="left", padx=(0, px(10)))
        item_counts = Counter(l.item_name for l in self.engine.listings if l.item_name)
        for word, _count in item_counts.most_common(MAX_SUGGESTIONS):
            Chip(suggest, word, command=lambda w=word: self.search_for(w)).pack(side="left", padx=(0, px(6)))
        Chip(suggest, "전체 매물", command=lambda: self.search_for("")).pack(side="left")

    def _build_body(self) -> None:
        body = tk.Frame(self.root, bg=Colors.BG)
        body.pack(fill="both", expand=True, padx=px(24), pady=(0, px(16)))

        self.tag_panel = TagPanel(
            body, on_toggle=self.on_toggle_tag, on_clear=self.on_clear_filters, on_price=self.on_price,
        )
        self.tag_panel.configure(width=px(340))
        self.tag_panel.pack_propagate(False)
        self.tag_panel.pack(side="left", fill="y")

        right = tk.Frame(body, bg=Colors.BG)
        right.pack(side="left", fill="both", expand=True, padx=(px(14), 0))

        actions = tk.Frame(right, bg=Colors.BG)
        actions.pack(side="bottom", fill="x", pady=(px(12), 0))
        tk.Label(
            actions, text="지금 걸러진 매물로 다음 단계를 진행해요", font=font(9), bg=Colors.BG, fg=Colors.MUTED,
        ).pack(side="left")
        ttk.Button(actions, text="적정가 산출", style="Primary.TButton", command=self.open_fair_price).pack(side="right")
        ttk.Button(actions, text="시세 종합 보기", style="Secondary.TButton", command=self.open_market_summary).pack(
            side="right", padx=(0, px(8)))

        self.result_view = ResultView(
            right,
            on_sort=self.on_sort,
            on_remove_tag=self.on_toggle_tag,
            on_clear_price=lambda: self.on_price(None, None),
            on_clear_all=self.on_clear_filters,
            on_open=self.on_open_listing,
        )
        self.result_view.pack(side="top", fill="both", expand=True)

    def _build_statusbar(self) -> None:
        bar = tk.Frame(self.root, bg=Colors.SURFACE)
        bar.pack(side="bottom", fill="x")
        Divider(bar).pack(fill="x")
        inner = tk.Frame(bar, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(28), pady=px(6))
        tk.Label(inner, text=f"데이터 파일: {self.data_path.name}", font=font(9), bg=Colors.SURFACE,
                 fg=Colors.MUTED).pack(side="left")
        tk.Label(inner, text="표의 매물을 더블클릭하면 상세 정보가 열려요", font=font(9), bg=Colors.SURFACE,
                 fg=Colors.MUTED).pack(side="right")

    # ── 동작 ─────────────────────────────────────────
    def refresh(self) -> None:
        e = self.engine
        self.tag_panel.render(e.facets(), e.searched)
        self.result_view.show(
            searched=e.searched, query=e.query, results=e.results(), selected=e.selected_tags(),
            price_range=(e.price_min, e.price_max), sort_mode=e.sort_mode,
        )

    def search_for(self, query: str) -> None:
        self.search_entry.set_value(query)
        self.on_search()

    def on_search(self) -> None:
        self.engine.search(self.search_entry.get_value())
        self.tag_panel.reset_price()
        self.tag_panel.scroll.scroll_to_top()
        self.refresh()

    def on_toggle_tag(self, key: str, value: str) -> None:
        self.engine.toggle_tag(key, value)
        self.refresh()

    def on_price(self, low: int | None, high: int | None) -> None:
        self.engine.set_price_range(low, high)
        if low is None and high is None:
            self.tag_panel.reset_price()
        self.refresh()

    def on_clear_filters(self) -> None:
        self.engine.clear_filters()
        self.tag_panel.reset_price()
        self.refresh()

    def on_sort(self, mode: str) -> None:
        self.engine.set_sort(mode)
        self.refresh()

    def on_open_listing(self, listing: Listing) -> None:
        DetailDialog(self.root, listing)

    # ── 다른 기능과 연결되는 자리 ──────────────────────
    def _current_results(self) -> list[Listing] | None:
        if not self.engine.searched:
            messagebox.showinfo(APP_NAME, "먼저 품목을 검색해 주세요.", parent=self.root)
            return None
        results = self.engine.results()
        if not results:
            messagebox.showinfo(APP_NAME, "조건에 맞는 매물이 없어요.", parent=self.root)
            return None
        return results

    def open_market_summary(self) -> None:
        """기능2(어플별 최저·최고·평균 시세) 화면을 여는 자리."""
        results = self._current_results()
        if results is None:
            return
        e = self.engine
        MarketSummaryDialog(
            self.root, results, query=e.query, selected=e.selected_tags(), price_range=(e.price_min, e.price_max),
        )

    def open_fair_price(self) -> None:
        """기능3(매물별 적정가 산출) 화면을 여는 자리."""
        results = self._current_results()
        if results is None:
            return
        # TODO(기능3 담당): to_records(results)(past_price·date 포함)와 선택한 태그(self.engine.selected_tags())로
        #                  적정가 화면을 띄우도록 연결
        messagebox.showinfo(
            "적정가 산출",
            f"기능3(적정가 산출)은 준비 중이에요.\n현재 조건의 매물 {len(results):,}건과 선택한 태그가 전달돼요.",
            parent=self.root,
        )
