"""매물을 더블클릭했을 때 뜨는 상세 정보 창."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk

from core.data_loader import Listing
from core.tag_search import TAG_GROUPS

from .theme import Colors, font, px
from .widgets import Chip, Divider, FlowFrame

# 상세 창에서 '태그'로 보여줄 그룹 (플랫폼·거래상태·지역은 위쪽 정보에 이미 나옴)
_INFO_KEYS = {"platform", "status", "region"}


class DetailDialog(tk.Toplevel):
    def __init__(self, master: tk.Misc, listing: Listing):
        super().__init__(master)
        self.title("매물 상세 정보")
        self.configure(bg=Colors.SURFACE)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())

        body = tk.Frame(self, bg=Colors.SURFACE)
        body.pack(fill="both", expand=True, padx=px(26), pady=px(22))

        badges = tk.Frame(body, bg=Colors.SURFACE)
        badges.pack(anchor="w")
        _badge(badges, listing.platform, Colors.PLATFORM.get(listing.platform, Colors.SUBTEXT))
        status_color = {"판매완료": Colors.SOLD, "예약중": Colors.RESERVED}.get(listing.status, Colors.PRIMARY)
        _badge(badges, listing.status, status_color)

        tk.Label(
            body, text=listing.title, font=font(13, True), bg=Colors.SURFACE, fg=Colors.TEXT,
            wraplength=px(440), justify="left", anchor="w",
        ).pack(fill="x", pady=(px(12), px(4)))
        tk.Label(
            body, text=f"{listing.price:,}원", font=font(18, True), bg=Colors.SURFACE, fg=Colors.PRIMARY, anchor="w",
        ).pack(fill="x")

        info = tk.Frame(body, bg=Colors.SURFACE)
        info.pack(fill="x", pady=(px(14), px(14)))
        rows = [
            ("매물 ID", listing.listing_id),
            ("검색 품목", listing.item_name or "-"),
            ("직전 거래가", f"{listing.past_price:,}원" if listing.past_price else "-"),
            ("지역", listing.region or "-"),
            ("등록일", listing.date.replace("-", ".") or "-"),
        ]
        for r, (name, value) in enumerate(rows):
            tk.Label(info, text=name, font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).grid(row=r, column=0, sticky="w", pady=px(2))
            tk.Label(info, text=value, font=font(10), bg=Colors.SURFACE, fg=Colors.TEXT).grid(row=r, column=1, sticky="w", padx=(px(16), 0))

        Divider(body).pack(fill="x", pady=(0, px(14)))
        tk.Label(body, text="매물 태그", font=font(10, True), bg=Colors.SURFACE, fg=Colors.TEXT).pack(anchor="w")

        grid = tk.Frame(body, bg=Colors.SURFACE)
        grid.pack(fill="x", pady=(px(8), 0))
        grid.columnconfigure(1, weight=1)
        row = 0
        for group in TAG_GROUPS:
            values = listing.tags.get(group.key, [])
            if group.key in _INFO_KEYS or not values:
                continue
            tk.Label(grid, text=group.label, font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED, width=8, anchor="w").grid(
                row=row, column=0, sticky="nw", pady=px(4))
            flow = FlowFrame(grid)
            flow.grid(row=row, column=1, sticky="ew", pady=px(3))
            for value in values:
                flow.add(Chip(flow, value, variant="static"))
            row += 1
        if row == 0:
            tk.Label(grid, text="찾은 태그가 없어요.", font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).grid(row=0, column=0)

        buttons = tk.Frame(body, bg=Colors.SURFACE)
        buttons.pack(fill="x", pady=(px(20), 0))
        ttk.Button(buttons, text="닫기", style="Secondary.TButton", command=self.destroy).pack(side="right")
        if listing.url and "example.com" not in listing.url:
            ttk.Button(
                buttons, text="원문 보기", style="Primary.TButton", command=lambda: webbrowser.open(listing.url),
            ).pack(side="right", padx=(0, px(8)))
        else:
            tk.Label(buttons, text="※ 예시 데이터라 실제 원문 링크가 없어요", font=font(9), bg=Colors.SURFACE,
                     fg=Colors.MUTED).pack(side="left")

        self.bind("<Escape>", lambda _e: self.destroy())
        self._center_on(master.winfo_toplevel())
        self.grab_set()
        self.focus_set()

    def _center_on(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")


def _badge(parent: tk.Frame, text: str, color: str) -> None:
    tk.Label(
        parent, text=text, font=font(9, True), bg=color, fg="white", padx=px(8), pady=px(2),
    ).pack(side="left", padx=(0, px(6)))
