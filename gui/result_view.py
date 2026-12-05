"""오른쪽 검색 결과 영역: 결과 수·정렬 + 선택한 태그 + 매물 표."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from core.data_loader import Listing
from core.tag_search import SORT_OPTIONS, TagGroup

from .theme import Colors, font, px
from .widgets import Card, Chip, FlowFrame, LinkLabel

# (열 이름, 머리글, 기본 폭, 정렬, 폭 늘어남 여부)
COLUMNS = (
    ("platform", "플랫폼", 76, "center", False),
    ("title", "상품명", 270, "w", True),
    ("price", "가격", 96, "e", False),
    ("condition", "상태", 56, "center", False),
    ("status", "거래상태", 72, "center", False),
    ("region", "지역", 128, "w", False),
    ("posted", "등록일", 88, "center", False),
)


class ResultView(Card):
    def __init__(
        self, master, *,
        on_sort: Callable[[str], None],
        on_remove_tag: Callable[[str, str], None],
        on_clear_price: Callable[[], None],
        on_clear_all: Callable[[], None],
        on_open: Callable[[Listing], None],
    ):
        super().__init__(master)
        self._on_sort = on_sort
        self._on_remove_tag = on_remove_tag
        self._on_clear_price = on_clear_price
        self._on_clear_all = on_clear_all
        self._on_open = on_open
        self._by_iid: dict[str, Listing] = {}
        self._sort_mode = SORT_OPTIONS[0]

        self._build_header()
        self.selected_bar = tk.Frame(self, bg=Colors.SURFACE)
        self._build_table()

    # ── 화면 구성 ─────────────────────────────────────
    def _build_header(self) -> None:
        top = tk.Frame(self, bg=Colors.SURFACE)
        top.pack(fill="x", padx=px(20), pady=(px(16), px(10)))
        self.title_label = tk.Label(top, text="검색결과", font=font(13, True), bg=Colors.SURFACE, fg=Colors.TEXT)
        self.title_label.pack(side="left")
        self.count_label = tk.Label(top, text="", font=font(13, True), bg=Colors.SURFACE, fg=Colors.PRIMARY)
        self.count_label.pack(side="left", padx=(px(8), 0))

        sort_box = tk.Frame(top, bg=Colors.SURFACE)
        sort_box.pack(side="right")
        self._sort_labels: dict[str, tk.Label] = {}
        for i, mode in enumerate(SORT_OPTIONS):
            if i:
                tk.Label(sort_box, text="·", bg=Colors.SURFACE, fg=Colors.DISABLED).pack(side="left", padx=px(4))
            label = tk.Label(sort_box, text=mode, bg=Colors.SURFACE, cursor="hand2")
            label.pack(side="left")
            label.bind("<Button-1>", lambda _e, m=mode: self._on_sort(m))
            self._sort_labels[mode] = label

    def _build_table(self) -> None:
        self.table_frame = tk.Frame(self, bg=Colors.SURFACE)
        self.table_frame.pack(fill="both", expand=True, padx=px(20), pady=(px(4), px(16)))
        tk.Frame(self.table_frame, bg=Colors.BORDER, height=1).pack(side="top", fill="x")

        self.tree = ttk.Treeview(
            self.table_frame, columns=[c[0] for c in COLUMNS], show="headings", selectmode="browse",
        )
        vsb = ttk.Scrollbar(self.table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)

        for key, heading, width, anchor, stretch in COLUMNS:
            self.tree.heading(key, text=heading, anchor=anchor if anchor != "e" else "e")
            self.tree.column(key, width=px(width), minwidth=px(min(width, 70)), anchor=anchor, stretch=stretch)
        # 머리글 클릭 정렬
        self.tree.heading("price", command=self._sort_by_price_heading)
        self.tree.heading("posted", command=lambda: self._on_sort("최신순"))

        self.tree.tag_configure("stripe", background=Colors.STRIPE)
        self.tree.tag_configure("sold", foreground=Colors.SOLD)
        self.tree.tag_configure("reserved", foreground=Colors.RESERVED)
        self.tree.bind("<Double-1>", self._open_selected)
        self.tree.bind("<Return>", self._open_selected)

        self.empty_label = tk.Label(
            self.table_frame, bg=Colors.SURFACE, fg=Colors.MUTED, font=font(11), justify="center",
        )

    # ── 화면 갱신 ─────────────────────────────────────
    def show(
        self, *, searched: bool, query: str, results: list[Listing],
        selected: list[tuple[TagGroup, str]], price_range: tuple[int | None, int | None], sort_mode: str,
    ) -> None:
        self._sort_mode = sort_mode
        if not searched:
            self.title_label.configure(text="검색결과")
            self.count_label.configure(text="")
        else:
            self.title_label.configure(text=f"'{query}' 검색결과" if query else "전체 매물")
            self.count_label.configure(text=f"{len(results):,}건")
        for mode, label in self._sort_labels.items():
            active = mode == sort_mode
            label.configure(font=font(9, active), fg=Colors.PRIMARY if active else Colors.MUTED)
        self.tree.heading("price", text=f"가격 {'▲' if sort_mode == '낮은 가격순' else '▼' if sort_mode == '높은 가격순' else ''}".strip())
        self.tree.heading("posted", text="등록일 ▼" if sort_mode == "최신순" else "등록일")

        self._render_selected(selected, price_range)
        self._fill_rows(results)

        if not searched:
            self._show_empty("찾고 싶은 품목을 검색해 보세요\n\n예) 무선 헤드셋 · 아이폰 15 · 맥북 에어")
        elif not results:
            self._show_empty("조건에 맞는 매물이 없어요\n\n선택한 태그를 몇 개 해제해 보세요")
        else:
            self.empty_label.place_forget()

    def _render_selected(self, selected: list[tuple[TagGroup, str]], price_range) -> None:
        for child in self.selected_bar.winfo_children():
            child.destroy()
        low, high = price_range
        if not selected and low is None and high is None:
            self.selected_bar.pack_forget()
            return

        self.selected_bar.pack(fill="x", padx=px(20), pady=(0, px(10)), before=self.table_frame)
        flow = FlowFrame(self.selected_bar)
        flow.pack(fill="x")
        flow.add(tk.Label(flow, text="선택한 조건", font=font(9, True), bg=Colors.SURFACE, fg=Colors.SUBTEXT, pady=px(4)))
        if low is not None or high is not None:
            text = f"가격: {_won(low) if low is not None else ''} ~ {_won(high) if high is not None else ''}"
            flow.add(Chip(flow, text, variant="removable", command=self._on_clear_price))
        for group, value in selected:
            flow.add(Chip(
                flow, f"{group.label}: {value}", variant="removable",
                command=lambda k=group.key, v=value: self._on_remove_tag(k, v),
            ))
        link = LinkLabel(flow, "모두 지우기", self._on_clear_all)
        link.configure(pady=px(4))
        flow.add(link)

    def _fill_rows(self, results: list[Listing]) -> None:
        self.tree.delete(*self.tree.get_children())
        self._by_iid.clear()
        for i, item in enumerate(results):
            tags = ["stripe"] if i % 2 else []
            if item.status == "판매완료":
                tags.append("sold")
            elif item.status == "예약중":
                tags.append("reserved")
            iid = self.tree.insert("", "end", values=(
                item.platform,
                item.title,
                f"{item.price:,}원",
                item.tag_text("condition"),
                item.status,
                item.region,
                item.date.replace("-", "."),
            ), tags=tags)
            self._by_iid[iid] = item
        if results:
            self.tree.yview_moveto(0)

    def _show_empty(self, text: str) -> None:
        self.empty_label.configure(text=text)
        self.empty_label.place(relx=0.5, rely=0.45, anchor="center")
        self.empty_label.lift()

    # ── 이벤트 ───────────────────────────────────────
    def _sort_by_price_heading(self) -> None:
        self._on_sort("높은 가격순" if self._sort_mode == "낮은 가격순" else "낮은 가격순")

    def _open_selected(self, _event=None) -> None:
        selection = self.tree.selection()
        if selection and selection[0] in self._by_iid:
            self._on_open(self._by_iid[selection[0]])


def _won(value: int) -> str:
    return f"{value:,}원"
