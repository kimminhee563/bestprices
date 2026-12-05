"""왼쪽 '태그로 좁혀보기' 패널: 가격 범위 + 그룹별 태그 칩."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from core.data_loader import parse_price
from core.tag_search import TAG_GROUPS, Facet

from .theme import Colors, font, px
from .widgets import Card, Chip, Divider, FlowFrame, LinkLabel, PlaceholderEntry, ScrollableFrame


class TagPanel(Card):
    def __init__(
        self, master, *,
        on_toggle: Callable[[str, str], None],
        on_clear: Callable[[], None],
        on_price: Callable[[int | None, int | None], None],
    ):
        super().__init__(master)
        self._on_toggle = on_toggle
        self._on_price = on_price
        self._collapsed = {g.key: g.collapsed for g in TAG_GROUPS}
        self._facets: list[Facet] = []
        self._searched = False

        head = tk.Frame(self, bg=Colors.SURFACE)
        head.pack(fill="x", padx=px(18), pady=(px(16), px(2)))
        tk.Label(head, text="태그로 좁혀보기", font=font(12, True), bg=Colors.SURFACE, fg=Colors.TEXT).pack(side="left")
        LinkLabel(head, "초기화", on_clear).pack(side="right")
        tk.Label(
            self, text="같은 그룹은 '또는', 다른 그룹끼리는 '그리고'로 걸러요.",
            font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED, anchor="w",
        ).pack(fill="x", padx=px(18))
        Divider(self).pack(fill="x", pady=(px(12), 0))

        self.scroll = ScrollableFrame(self)
        self.scroll.pack(fill="both", expand=True)
        self._build_price(self.scroll.inner)
        self.groups = tk.Frame(self.scroll.inner, bg=Colors.SURFACE)
        self.groups.pack(fill="x", pady=(0, px(12)))

    # ── 가격 범위 ─────────────────────────────────────
    def _build_price(self, parent: tk.Frame) -> None:
        section = tk.Frame(parent, bg=Colors.SURFACE)
        section.pack(fill="x", padx=px(18), pady=(px(14), px(12)))
        tk.Label(section, text="가격 (원)", font=font(10, True), bg=Colors.SURFACE, fg=Colors.TEXT).pack(anchor="w")

        row = tk.Frame(section, bg=Colors.SURFACE)
        row.pack(fill="x", pady=(px(8), 0))
        self.min_entry = PlaceholderEntry(row, "최소", width=9, font=font(10))
        self.min_entry.pack(side="left")
        tk.Label(row, text="~", bg=Colors.SURFACE, fg=Colors.MUTED).pack(side="left", padx=px(5))
        self.max_entry = PlaceholderEntry(row, "최대", width=9, font=font(10))
        self.max_entry.pack(side="left")
        ttk.Button(row, text="적용", style="Small.TButton", command=self._apply_price).pack(side="left", padx=(px(6), 0))
        for entry in (self.min_entry, self.max_entry):
            entry.bind("<Return>", lambda _e: self._apply_price())
        Divider(parent).pack(fill="x")

    def _apply_price(self) -> None:
        texts = (self.min_entry.get_value(), self.max_entry.get_value())
        values = [parse_price(t) if t else None for t in texts]
        if any(t and v is None for t, v in zip(texts, values)):
            messagebox.showwarning("가격 입력", "가격은 숫자로 입력해 주세요.\n예) 50000", parent=self)
            return
        self._on_price(*values)

    def reset_price(self) -> None:
        self.min_entry.set_value("")
        self.max_entry.set_value("")

    # ── 태그 그룹 ─────────────────────────────────────
    def render(self, facets: list[Facet], searched: bool) -> None:
        self._facets, self._searched = facets, searched
        for child in self.groups.winfo_children():
            child.destroy()

        if not searched:
            self._hint("품목을 검색하면\n이곳에 태그가 나타나요.")
            return
        if not facets:
            self._hint("검색 결과가 없어 태그가 없어요.")
            return
        for i, facet in enumerate(facets):
            if i:
                Divider(self.groups, "#F0F2F6").pack(fill="x", padx=px(18))
            self._add_section(facet)

    def _hint(self, text: str) -> None:
        tk.Label(
            self.groups, text=text, font=font(10), bg=Colors.SURFACE, fg=Colors.MUTED, justify="center",
        ).pack(pady=px(40))

    def _add_section(self, facet: Facet) -> None:
        key = facet.group.key
        collapsed = self._collapsed.get(key, False)

        section = tk.Frame(self.groups, bg=Colors.SURFACE)
        section.pack(fill="x", padx=px(18), pady=(px(12), px(12)))

        head = tk.Frame(section, bg=Colors.SURFACE, cursor="hand2")
        head.pack(fill="x")
        title = tk.Label(
            head, text=facet.group.label, font=font(10, True), bg=Colors.SURFACE, fg=Colors.TEXT, cursor="hand2",
        )
        title.pack(side="left")
        if facet.selected_count:
            tk.Label(
                head, text=f"{facet.selected_count}개 선택", font=font(8, True),
                bg=Colors.PRIMARY_SOFT, fg=Colors.PRIMARY, padx=px(6),
            ).pack(side="left", padx=(px(6), 0))
        arrow = tk.Label(
            head, text="▸" if collapsed else "▾", font=font(10), bg=Colors.SURFACE, fg=Colors.MUTED, cursor="hand2",
        )
        arrow.pack(side="right")
        for widget in (head, title, arrow):
            widget.bind("<Button-1>", lambda _e, k=key: self._toggle_section(k))

        if collapsed:
            return
        flow = FlowFrame(section)
        flow.pack(fill="x", pady=(px(10), 0))
        for option in facet.options:
            flow.add(Chip(
                flow, option.value, count=option.count, selected=option.selected,
                enabled=option.count > 0 or option.selected,
                command=lambda v=option.value: self._on_toggle(key, v),
            ))

    def _toggle_section(self, key: str) -> None:
        self._collapsed[key] = not self._collapsed.get(key, False)
        self.render(self._facets, self._searched)
