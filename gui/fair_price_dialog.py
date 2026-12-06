"""'적정가 산출' 창 (기능3): 조건 입력 → 적정가·권장가·미래 예상가 카드, 시세 추이 그래프, 설명.

계산은 feature3.run_feature3(), 여기서는 입력을 받고 결과를 보여주기만 한다.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Mapping

from core.tag_search import TagGroup

from .theme import Colors, font, px
from .widgets import Card, Chip, Divider, FlowFrame, ScrollableFrame

_PRICE_BASIS = {
    "transaction": "실제 거래가",
    "sold_listing": "판매완료 매물 표시가",
    "listed": "등록가",
    "feature2_summary": "기능2 집계 시세",
}
_LEVEL = {"high": "높음", "medium": "보통", "low": "낮음"}
# 기능1 구성품 태그 → 기능3 구성품 선택값
_COMPONENT_TO_ACCESSORY = {"풀박스": "전체", "박스 없음": "일부 누락", "단품": "본체만"}
_MAX_NAMES = 4


class FairPriceDialog(tk.Toplevel):
    """기능1의 현재 검색 결과(와 기능2 집계)를 기능3 분석 엔진에 전달하고 결과를 보여준다."""

    CONDITIONS = ("미개봉", "S급", "A급", "B급", "C급")
    ACCESSORIES = ("전체", "일부 누락", "본체만")

    def __init__(
        self,
        parent: tk.Misc,
        records: list[dict[str, Any]],
        selected_tags: list[tuple[TagGroup, str]],
        *,
        query: str = "",
        feature2_result: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(parent)
        self.records = records
        self.selected_tags = selected_tags
        self.feature2_result = feature2_result
        self.selected: dict[str, list[str]] = {}
        for group, value in selected_tags:
            self.selected.setdefault(group.key, []).append(value)
        self._canvas = None

        self.title("맞춤형 적정가 및 감가 예측")
        self.configure(bg=Colors.BG)
        self.transient(parent.winfo_toplevel())
        self.geometry(f"{px(960)}x{px(840)}")
        self.minsize(px(820), px(600))

        conditions = self.selected.get("condition", [])
        components = self.selected.get("components", [])
        self.condition_var = tk.StringVar(value=conditions[0] if len(conditions) == 1 else "A급")
        self.usage_var = tk.StringVar(value="12")
        self.accessories_var = tk.StringVar(
            value=_COMPONENT_TO_ACCESSORY.get(components[0], "일부 누락") if len(components) == 1 else "일부 누락"
        )
        self.months_var = tk.StringVar(value="3")

        self.mix_warning = self._mix_warning()
        self._build_header(query)
        self._build_footer()
        self.scroll = ScrollableFrame(self, bg=Colors.BG)
        self.scroll.pack(fill="both", expand=True)
        self._build_body(self.scroll.inner)

        self.bind("<Escape>", lambda _e: self.destroy())
        self._center_on(parent.winfo_toplevel())
        self.grab_set()
        self.focus_set()

    # ── 입력 해석 ─────────────────────────────────────
    def _single(self, key: str) -> str | None:
        """그 그룹에서 태그를 딱 하나 골랐을 때만 그 값 (여러 개면 하나로 정할 수 없음)."""
        values = self.selected.get(key, [])
        return values[0] if len(values) == 1 else None

    def _distinct(self, column: str) -> list[str]:
        return sorted({str(r.get(column) or "").strip() for r in self.records} - {""})

    def _mix_warning(self) -> str:
        """서로 다른 품목·모델이 섞여 있으면 적정가가 의미 없어지므로 경고 문구를 만든다."""
        def names(values: list[str]) -> str:
            more = f" 외 {len(values) - _MAX_NAMES}종" if len(values) > _MAX_NAMES else ""
            return ", ".join(values[:_MAX_NAMES]) + more

        categories = self._distinct("item_name")
        if len(categories) > 1:
            return (f"⚠ 서로 다른 품목({names(categories)})이 섞여 있어 적정가가 실제 시세와 크게 다를 수 있어요. "
                    "메인 화면에서 '품목'·'모델' 태그로 좁힌 뒤 분석해 주세요.")
        models = self._distinct("model")
        if self._single("model") is None and len(models) > 1:
            return (f"⚠ 모델이 {len(models)}종({names(models)}) 섞여 있어요. "
                    "'모델' 태그를 하나만 고르면 더 정확한 적정가가 나와요.")
        return ""

    # ── 화면 구성 ─────────────────────────────────────
    def _build_header(self, query: str) -> None:
        header = tk.Frame(self, bg=Colors.SURFACE)
        header.pack(fill="x")
        inner = tk.Frame(header, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(24), pady=(px(16), px(14)))

        tk.Label(
            inner, text=f"'{query}' 맞춤형 적정가 및 감가 예측" if query else "맞춤형 적정가 및 감가 예측",
            font=font(14, True), bg=Colors.SURFACE, fg=Colors.TEXT,
        ).pack(anchor="w")
        tk.Label(
            inner, text=f"기능1에서 걸러진 매물 {len(self.records):,}건을 기준으로 분석해요.",
            font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED,
        ).pack(anchor="w", pady=(px(2), 0))

        if self.selected_tags:
            flow = FlowFrame(inner)
            flow.pack(fill="x", pady=(px(10), 0))
            flow.add(tk.Label(flow, text="적용한 조건", font=font(9, True), bg=Colors.SURFACE,
                              fg=Colors.SUBTEXT, pady=px(4)))
            for group, value in self.selected_tags:
                flow.add(Chip(flow, f"{group.label}: {value}", variant="static"))
        if self.mix_warning:
            tk.Label(
                inner, text=self.mix_warning, font=font(9, True), bg=Colors.SURFACE, fg=Colors.RESERVED,
                anchor="w", justify="left", wraplength=px(880),
            ).pack(fill="x", pady=(px(10), 0))
        Divider(self).pack(fill="x")

    def _build_footer(self) -> None:
        bar = tk.Frame(self, bg=Colors.SURFACE)
        bar.pack(side="bottom", fill="x")
        Divider(bar).pack(fill="x")
        inner = tk.Frame(bar, bg=Colors.SURFACE)
        inner.pack(fill="x", padx=px(24), pady=px(10))
        tk.Label(
            inner, text="가중치는 수업 프로젝트용 초기값이에요. 실제 거래 전 참고용으로만 사용하세요.",
            font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED,
        ).pack(side="left")
        ttk.Button(inner, text="닫기", style="Secondary.TButton", command=self.destroy).pack(side="right")

    def _build_body(self, parent: tk.Frame) -> None:
        body = tk.Frame(parent, bg=Colors.BG)
        body.pack(fill="both", expand=True, padx=px(24), pady=px(18))

        form_card = Card(body)
        form_card.pack(fill="x")
        form = tk.Frame(form_card, bg=Colors.SURFACE)
        form.pack(fill="x", padx=px(20), pady=px(16))
        tk.Label(form, text="내 제품 조건", font=font(11, True), bg=Colors.SURFACE, fg=Colors.TEXT).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, px(10)))

        fields = (
            ("제품 상태", ttk.Combobox(form, textvariable=self.condition_var, values=self.CONDITIONS,
                                     state="readonly", width=14, font=font(10))),
            ("사용 기간(개월)", ttk.Spinbox(form, from_=0, to=120, textvariable=self.usage_var, width=14,
                                        font=font(10))),
            ("구성품", ttk.Combobox(form, textvariable=self.accessories_var, values=self.ACCESSORIES,
                                  state="readonly", width=14, font=font(10))),
            ("예측 시점(개월 후)", ttk.Spinbox(form, from_=1, to=24, textvariable=self.months_var, width=14,
                                          font=font(10))),
        )
        for index, (label, widget) in enumerate(fields):
            row, col = 1 + index // 2, (index % 2) * 2
            tk.Label(form, text=label, font=font(9), bg=Colors.SURFACE, fg=Colors.SUBTEXT).grid(
                row=row, column=col, sticky="w", padx=(0 if col == 0 else px(24), px(12)), pady=px(5))
            widget.grid(row=row, column=col + 1, sticky="ew", pady=px(5))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)
        ttk.Button(form, text="적정가 분석 실행", style="Primary.TButton", command=self.run_analysis).grid(
            row=3, column=0, columnspan=4, sticky="ew", pady=(px(12), 0))

        self.result_area = tk.Frame(body, bg=Colors.BG)
        self.result_area.pack(fill="both", expand=True, pady=(px(14), 0))
        tk.Label(
            self.result_area, text="조건을 확인하고 '적정가 분석 실행'을 눌러 주세요.",
            font=font(10), bg=Colors.BG, fg=Colors.MUTED,
        ).pack(pady=px(30))

    # ── 분석 ─────────────────────────────────────────
    def _read_int(self, var: tk.StringVar, label: str, low: int, high: int) -> int | None:
        try:
            value = int(str(var.get()).strip())
        except ValueError:
            value = None
        if value is None or not low <= value <= high:
            messagebox.showerror("입력 확인", f"{label}은(는) {low}~{high} 사이의 정수로 입력해 주세요.", parent=self)
            return None
        return value

    def run_analysis(self) -> None:
        usage = self._read_int(self.usage_var, "사용 기간", 0, 120)
        months = self._read_int(self.months_var, "예측 시점", 1, 24)
        if usage is None or months is None:
            return
        try:
            import pandas as pd

            from feature3 import run_feature3

            frame = pd.DataFrame(self.records)
            result = run_feature3(
                listings_df=frame,
                feature2_result=self.feature2_result,
                user_options={
                    "model": self._single("model"),
                    "condition": self.condition_var.get(),
                    "usage_months": usage,
                    "accessories": self.accessories_var.get(),
                    "storage_gb": self._single("storage"),
                    "months_ahead": months,
                },
                history_df=frame,
            )
        except (ImportError, ValueError, TypeError, KeyError) as error:
            messagebox.showerror("분석 오류", str(error), parent=self)
            return
        self._render(result, months)

    # ── 결과 표시 ─────────────────────────────────────
    def _render(self, result: dict[str, Any], months: int) -> None:
        for child in self.result_area.winfo_children():
            child.destroy()
        self._canvas = None

        summary, forecast = result["summary"], result["depreciation"]
        quality, status = result["data_quality"], result["status"]

        if not status["success"]:
            tk.Label(
                self.result_area, text="적정가를 산출할 유효한 시장 가격이 없어요. 검색 조건을 바꿔 보세요.",
                font=font(10, True), bg=Colors.BG, fg=Colors.RESERVED,
            ).pack(pady=px(30))
            result["figure"].clear()
            return

        cards = tk.Frame(self.result_area, bg=Colors.BG)
        cards.pack(fill="x")
        for col in range(3):
            cards.columnconfigure(col, weight=1, uniform="cards")
        fair_range = _range(summary["fair_price_low"], summary["fair_price_high"])
        future_range = _range(forecast["predicted_price_lower"], forecast["predicted_price_upper"])
        items = (
            ("현재 시장 시세", _won(summary["market_price"]),
             f"{_PRICE_BASIS.get(status['price_basis'], '시장가')} {status['sample_count']:,}건 중앙값"
             if status["sample_count"] else _PRICE_BASIS.get(status["price_basis"], ""), False),
            ("맞춤형 적정가", _won(summary["estimated_price"]), f"참고 범위 {fair_range}" if fair_range else "", True),
            (f"{months}개월 후 예상가", _won(forecast["predicted_price"]),
             f"예상 범위 {future_range}" if future_range else status["forecast_reason"], False),
            ("권장 구매가", _won(summary["recommended_buy_price"]), "이 가격 이하면 사기 좋아요", False),
            ("권장 판매가", _won(summary["recommended_sell_price"]), "이 가격 근처로 올려 보세요", False),
            ("데이터 품질", f"{quality['current_price_score']}점",
             f"현재가 {_LEVEL.get(quality['current_price_label'], quality['current_price_label'])}"
             f" · 예측 신뢰도 {_LEVEL.get(forecast['confidence'], forecast['confidence'])}", False),
        )
        for index, (title, value, sub, highlight) in enumerate(items):
            card = Card(cards)
            card.grid(row=index // 3, column=index % 3, sticky="nsew",
                      padx=(0 if index % 3 == 0 else px(10), 0), pady=(0 if index < 3 else px(10), 0))
            tk.Label(card, text=title, font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).pack(
                anchor="w", padx=px(16), pady=(px(14), 0))
            tk.Label(card, text=value, font=font(16, True), bg=Colors.SURFACE,
                     fg=Colors.PRIMARY if highlight else Colors.TEXT).pack(anchor="w", padx=px(16), pady=(px(2), 0))
            tk.Label(card, text=sub or " ", font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED, anchor="w",
                     justify="left", wraplength=px(260)).pack(fill="x", padx=px(16), pady=(0, px(14)))

        self._render_models(result)
        self._render_chart(result["figure"])
        self._render_notes(result)
        self.scroll.scroll_to_top()

    def _render_models(self, result: dict[str, Any]) -> None:
        forecast, selection = result["depreciation"], result["model_selection"]
        card = Card(self.result_area)
        card.pack(fill="x", pady=(px(14), 0))
        grid = tk.Frame(card, bg=Colors.SURFACE)
        grid.pack(fill="x", padx=px(16), pady=px(12))
        model_text = forecast["model_label"] or "데이터 부족"
        if forecast["cv_mae"] is not None:
            model_text += f"  (검증 오차 MAE {forecast['cv_mae']:,.0f}원)"
        rows = [
            ("현재가 모델", selection["current_model_label"]),
            ("예측 모델", model_text),
        ]
        f2_summary = (self.feature2_result or {}).get("summary") or {}
        if f2_summary.get("total_count"):
            rows.append(("기능2 평균 시세", f"{f2_summary['avg_price']:,}원 (어플별 시세 종합, 참고용)"))
        for r, (name, value) in enumerate(rows):
            tk.Label(grid, text=name, font=font(9), bg=Colors.SURFACE, fg=Colors.MUTED).grid(
                row=r, column=0, sticky="w", pady=px(2))
            tk.Label(grid, text=value, font=font(10), bg=Colors.SURFACE, fg=Colors.TEXT).grid(
                row=r, column=1, sticky="w", padx=(px(16), 0))

    def _render_chart(self, figure) -> None:
        card = Card(self.result_area)
        card.pack(fill="x", pady=(px(14), 0))
        try:
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        except ImportError:  # pragma: no cover
            tk.Label(card, text="그래프를 보려면 matplotlib 설치가 필요해요", font=font(10),
                     bg=Colors.SURFACE, fg=Colors.MUTED, pady=px(40)).pack()
            return
        figure.set_dpi(px(100))
        figure.set_size_inches(8, 3.8)
        figure.patch.set_facecolor(Colors.SURFACE)
        self._canvas = FigureCanvasTkAgg(figure, master=card)
        self._canvas.get_tk_widget().pack(fill="both", expand=True, padx=px(8), pady=px(8))
        self._canvas.draw()

    def _render_notes(self, result: dict[str, Any]) -> None:
        notes = tk.Frame(self.result_area, bg=Colors.BG)
        notes.pack(fill="x", pady=(px(12), 0))

        def note(text: str, color: str = Colors.SUBTEXT, bold: bool = False) -> None:
            tk.Label(notes, text=text, font=font(9, bold), bg=Colors.BG, fg=color, anchor="w",
                     justify="left", wraplength=px(880)).pack(fill="x", pady=px(2))

        if self.mix_warning:
            note(self.mix_warning, Colors.RESERVED, True)
        note(result["recommendation"], Colors.PRIMARY, True)
        note(result["explanation"])
        for warning in result["status"]["warnings"]:
            note(f"· {warning}", Colors.MUTED)

    def _center_on(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")


def _won(value: int | None) -> str:
    return f"{value:,}원" if value is not None else "데이터 부족"


def _range(low: int | None, high: int | None) -> str:
    return f"{low:,} ~ {high:,}원" if low is not None and high is not None else ""
