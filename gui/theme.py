"""색상·글꼴·ttk 스타일 등 화면 디자인 설정을 한곳에 모아둔 파일."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

FONT_FAMILY = "맑은 고딕"


class Colors:
    BG = "#F4F6FA"            # 창 배경
    SURFACE = "#FFFFFF"       # 카드 배경
    BORDER = "#E2E6EE"
    HEADING = "#F7F8FB"       # 표 머리글 배경
    TEXT = "#1F2937"
    SUBTEXT = "#4B5563"
    MUTED = "#8A94A6"
    DISABLED = "#C3C9D4"
    PRIMARY = "#3B5BDB"
    PRIMARY_HOVER = "#2F4AC0"
    PRIMARY_SOFT = "#EDF1FE"
    CHIP_HOVER = "#F1F4FA"
    STRIPE = "#FAFBFD"
    SOLD = "#A0A7B4"
    RESERVED = "#E8590C"
    PLATFORM = {"당근": "#F76707", "번개장터": "#E03131", "중고나라": "#2B8A3E"}


_scale = 1.0


def init_scaling(root: tk.Tk) -> None:
    """고해상도(125%, 150%) 화면에서도 픽셀 크기가 맞도록 배율을 계산한다."""
    global _scale
    _scale = max(1.0, root.winfo_fpixels("1i") / 96)


def px(value: float) -> int:
    """디자인 기준(100%) 픽셀 값 → 현재 화면 배율 픽셀 값."""
    return int(round(value * _scale))


def font(size: int = 10, bold: bool = False) -> tuple:
    return (FONT_FAMILY, size, "bold") if bold else (FONT_FAMILY, size)


def setup_styles(root: tk.Tk) -> None:
    c = Colors
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=font(10), background=c.BG, foreground=c.TEXT)

    # 표(Treeview)
    style.configure(
        "Treeview", background=c.SURFACE, fieldbackground=c.SURFACE, foreground=c.TEXT,
        rowheight=px(34), borderwidth=0, font=font(10),
    )
    style.map("Treeview", background=[("selected", c.PRIMARY_SOFT)], foreground=[("selected", c.TEXT)])
    style.configure(
        "Treeview.Heading", background=c.HEADING, foreground=c.SUBTEXT, font=font(9, True),
        relief="flat", borderwidth=0, padding=(px(8), px(7)),
    )
    style.map("Treeview.Heading", background=[("active", "#EEF1F6")])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])  # 바깥 테두리 제거

    # 버튼
    style.configure(
        "Primary.TButton", background=c.PRIMARY, foreground="white", font=font(10, True),
        padding=(px(18), px(8)), borderwidth=0, focuscolor=c.PRIMARY,
        lightcolor=c.PRIMARY, darkcolor=c.PRIMARY, bordercolor=c.PRIMARY,
    )
    style.map(
        "Primary.TButton",
        background=[("pressed", c.PRIMARY_HOVER), ("active", c.PRIMARY_HOVER)],
        lightcolor=[("active", c.PRIMARY_HOVER)], darkcolor=[("active", c.PRIMARY_HOVER)],
    )
    style.configure(
        "Secondary.TButton", background=c.SURFACE, foreground=c.TEXT, font=font(10),
        padding=(px(14), px(7)), bordercolor=c.BORDER, lightcolor=c.SURFACE, darkcolor=c.SURFACE,
        focuscolor=c.SURFACE,
    )
    style.map("Secondary.TButton", background=[("pressed", c.BORDER), ("active", c.CHIP_HOVER)])
    style.configure(
        "Small.TButton", background=c.SURFACE, foreground=c.TEXT, font=font(9), padding=(px(10), px(3)),
        bordercolor=c.BORDER, lightcolor=c.SURFACE, darkcolor=c.SURFACE, focuscolor=c.SURFACE,
    )
    style.map("Small.TButton", background=[("pressed", c.BORDER), ("active", c.CHIP_HOVER)])

    # 입력창
    style.configure(
        "TEntry", fieldbackground=c.SURFACE, bordercolor=c.BORDER,
        lightcolor=c.SURFACE, darkcolor=c.SURFACE, padding=(px(8), px(5)),
    )
    style.map("TEntry", bordercolor=[("focus", c.PRIMARY)], lightcolor=[("focus", c.PRIMARY)])
    style.configure("Search.TEntry", padding=(px(12), px(8)))

    # 선택 상자 · 숫자 입력 (적정가 산출 창)
    for name in ("TCombobox", "TSpinbox"):
        style.configure(
            name, fieldbackground=c.SURFACE, background=c.SURFACE, bordercolor=c.BORDER,
            lightcolor=c.SURFACE, darkcolor=c.SURFACE, arrowcolor=c.SUBTEXT, padding=(px(8), px(4)),
        )
        style.map(
            name, fieldbackground=[("readonly", c.SURFACE)], selectbackground=[("readonly", c.SURFACE)],
            selectforeground=[("readonly", c.TEXT)], bordercolor=[("focus", c.PRIMARY)],
            background=[("active", c.CHIP_HOVER)],
        )

    # 스크롤바
    style.configure(
        "Vertical.TScrollbar", background="#D5DAE3", troughcolor=c.SURFACE, bordercolor=c.SURFACE,
        lightcolor="#D5DAE3", darkcolor="#D5DAE3", arrowcolor=c.MUTED, gripcount=0, arrowsize=px(12),
    )
    style.map("Vertical.TScrollbar", background=[("active", "#BFC6D2")])
