"""여러 화면에서 같이 쓰는 작은 위젯들 (카드, 태그 칩, 줄바꿈 배치, 스크롤 영역 등)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .theme import Colors, font, px


class Card(tk.Frame):
    """흰 배경 + 얇은 테두리 상자."""

    def __init__(self, master, **kw):
        kw.setdefault("bg", Colors.SURFACE)
        super().__init__(
            master, highlightthickness=1, highlightbackground=Colors.BORDER,
            highlightcolor=Colors.BORDER, bd=0, **kw,
        )


class Divider(tk.Frame):
    def __init__(self, master, color: str = Colors.BORDER):
        super().__init__(master, height=1, bg=color)


class LinkLabel(tk.Label):
    """글자형 버튼 (예: '초기화')."""

    def __init__(self, master, text: str, command: Callable[[], None], size: int = 9):
        super().__init__(
            master, text=text, fg=Colors.PRIMARY, bg=master["bg"], font=font(size), cursor="hand2",
        )
        self.bind("<Button-1>", lambda _e: command())
        self.bind("<Enter>", lambda _e: self.configure(font=(*font(size), "underline")))
        self.bind("<Leave>", lambda _e: self.configure(font=font(size)))


class Chip(tk.Label):
    """태그 칩. variant: 'toggle'(선택형) / 'removable'(✕로 지우기) / 'static'(표시만)."""

    def __init__(
        self, master, text: str, *, count: int | None = None, selected: bool = False,
        enabled: bool = True, command: Callable[[], None] | None = None,
        variant: str = "toggle", size: int = 9,
    ):
        label = text if count is None else f"{text}  {count}"
        if variant == "removable":
            label = f"{text}   ✕"
        super().__init__(
            master, text=label, font=font(size, selected), padx=px(10), pady=px(3), bd=0,
            highlightthickness=1,
        )
        self._selected = selected
        self._enabled = enabled and command is not None
        self._variant = variant
        self._command = command
        self._paint(hover=False)
        if self._enabled:
            self.configure(cursor="hand2")
            self.bind("<Enter>", lambda _e: self._paint(hover=True))
            self.bind("<Leave>", lambda _e: self._paint(hover=False))
            self.bind("<Button-1>", lambda _e: self._command())

    def _paint(self, hover: bool) -> None:
        c = Colors
        if self._variant in ("removable", "static"):
            bg, fg, border = c.PRIMARY_SOFT, c.PRIMARY, c.PRIMARY_SOFT
            if hover:
                border = c.PRIMARY
        elif self._selected:
            bg = fg_border = c.PRIMARY_HOVER if hover else c.PRIMARY
            fg, border = "white", fg_border
        elif not self._enabled:
            bg, fg, border = c.SURFACE, c.DISABLED, "#EEF0F4"
        else:
            bg, fg = (c.CHIP_HOVER, c.TEXT) if hover else (c.SURFACE, c.TEXT)
            border = c.PRIMARY if hover else c.BORDER
        self.configure(bg=bg, fg=fg, highlightbackground=border, highlightcolor=border)


class FlowFrame(tk.Frame):
    """자식 위젯을 가로로 나열하다가 폭이 모자라면 다음 줄로 넘기는 프레임 (태그 칩 배치용)."""

    def __init__(self, master, hgap: int = 6, vgap: int = 6, **kw):
        kw.setdefault("bg", master["bg"])
        super().__init__(master, height=1, **kw)
        self._items: list[tk.Widget] = []
        self._hgap, self._vgap = px(hgap), px(vgap)
        self._width = 0
        self._pending = False
        self.bind("<Configure>", self._on_configure)

    def add(self, widget: tk.Widget) -> tk.Widget:
        self._items.append(widget)
        if not self._pending:
            self._pending = True
            self.after_idle(self._relayout)
        return widget

    def _on_configure(self, event) -> None:
        if event.width != self._width:
            self._width = event.width
            self._relayout()

    def _available_width(self) -> int:
        widget: tk.Misc | None = self
        while widget is not None:          # 아직 화면에 안 그려졌으면 부모 폭을 참고
            width = widget.winfo_width()
            if width > 1:
                return width
            widget = widget.master
        return px(300)

    def _relayout(self) -> None:
        self._pending = False
        if not self.winfo_exists():
            return
        width = self._available_width()
        x = y = row_height = 0
        for item in self._items:
            w, h = item.winfo_reqwidth(), item.winfo_reqheight()
            if x > 0 and x + w > width:
                x, y = 0, y + row_height + self._vgap
                row_height = 0
            item.place(x=x, y=y)
            x += w + self._hgap
            row_height = max(row_height, h)
        self.configure(height=max(1, y + row_height))


class ScrollableFrame(tk.Frame):
    """세로 스크롤이 되는 영역. 내용은 .inner 프레임에 넣는다."""

    _instances: list["ScrollableFrame"] = []

    def __init__(self, master, bg: str = Colors.SURFACE):
        super().__init__(master, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")

        self.inner.bind("<Configure>", lambda _e: self._update_region())
        self.canvas.bind("<Configure>", self._on_canvas_resize)

        if not ScrollableFrame._instances:
            self.bind_all("<MouseWheel>", ScrollableFrame._dispatch_wheel, add="+")
        ScrollableFrame._instances.append(self)
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_canvas_resize(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)
        self._update_region()

    def _update_region(self) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        overflow = self.inner.winfo_reqheight() > self.canvas.winfo_height()
        if overflow and not self.vsb.winfo_ismapped():
            self.vsb.pack(side="right", fill="y", before=self.canvas)
        elif not overflow and self.vsb.winfo_ismapped():
            self.vsb.pack_forget()
            self.canvas.yview_moveto(0)

    def scroll_to_top(self) -> None:
        self.canvas.yview_moveto(0)

    def _on_destroy(self, event) -> None:
        if event.widget is self and self in ScrollableFrame._instances:
            ScrollableFrame._instances.remove(self)

    @staticmethod
    def _dispatch_wheel(event) -> None:
        """마우스 휠: 포인터 아래에 있는 스크롤 영역만 움직인다."""
        try:
            target = event.widget.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError, AttributeError):
            return
        if target is None:
            return
        path = str(target)
        for frame in ScrollableFrame._instances:
            if path == str(frame) or path.startswith(str(frame) + "."):
                if frame.inner.winfo_reqheight() > frame.canvas.winfo_height():
                    step = -1 if event.delta > 0 else 1
                    frame.canvas.yview_scroll(step * max(1, abs(event.delta) // 120) * 2, "units")
                return


class PlaceholderEntry(ttk.Entry):
    """비어 있을 때 회색 안내 문구를 보여주는 입력창."""

    def __init__(self, master, placeholder: str, **kw):
        self.var = tk.StringVar()
        super().__init__(master, textvariable=self.var, **kw)
        self._placeholder = placeholder
        self._showing = False
        self.bind("<FocusIn>", lambda _e: self._hide())
        self.bind("<FocusOut>", lambda _e: self._show())
        self._show()

    def _show(self) -> None:
        if not self.var.get():
            self._showing = True
            self.var.set(self._placeholder)
            self.configure(foreground=Colors.MUTED)

    def _hide(self) -> None:
        if self._showing:
            self._showing = False
            self.var.set("")
            self.configure(foreground=Colors.TEXT)

    def get_value(self) -> str:
        return "" if self._showing else self.var.get().strip()

    def set_value(self, text: str) -> None:
        self._hide()
        self.var.set(text)
        if not text and self.focus_get() is not self:
            self._show()
