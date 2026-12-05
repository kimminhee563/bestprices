"""기능3의 적정가·감가 예측 결과를 보여주는 최소 Tkinter 대화상자."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any


class FairPriceDialog(tk.Toplevel):
    """기능1의 현재 검색 결과를 기능3 분석 엔진에 전달한다."""

    CONDITIONS = ("미개봉", "S급", "A급", "B급", "C급")
    ACCESSORIES = ("전체", "일부 누락", "본체만")

    def __init__(
        self,
        parent: tk.Misc,
        records: list[dict[str, Any]],
        selected_tags: list[tuple[Any, str]],
    ) -> None:
        super().__init__(parent)
        self.records = records
        self.selected = self._selected_map(selected_tags)
        self.title("맞춤형 적정가 및 감가 예측")
        self.geometry("700x720")
        self.minsize(620, 620)
        self.transient(parent)

        default_condition = self.selected.get("condition", "A급")
        default_accessories = (
            "전체" if self.selected.get("components") == "풀박스" else "일부 누락"
        )
        self.condition_var = tk.StringVar(value=default_condition)
        self.usage_var = tk.IntVar(value=12)
        self.accessories_var = tk.StringVar(value=default_accessories)
        self.months_var = tk.IntVar(value=3)
        self.result_var = tk.StringVar(value="조건을 선택하고 분석을 실행해 주세요.")

        self._build()
        self.grab_set()

    @staticmethod
    def _selected_map(selected_tags: list[tuple[Any, str]]) -> dict[str, str]:
        selected: dict[str, str] = {}
        for group, value in selected_tags:
            selected.setdefault(group.key, value)
        return selected

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=20)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="맞춤형 적정가 및 감가 예측", font=("맑은 고딕", 16, "bold")).pack(
            anchor="w"
        )
        ttk.Label(
            outer,
            text=f"현재 검색 결과 {len(self.records):,}건을 기준으로 분석합니다.",
        ).pack(anchor="w", pady=(4, 16))

        form = ttk.LabelFrame(outer, text="제품 조건", padding=14)
        form.pack(fill="x")
        self._form_row(form, 0, "제품 상태", ttk.Combobox(
            form, textvariable=self.condition_var, values=self.CONDITIONS, state="readonly"
        ))
        self._form_row(form, 1, "사용 기간(개월)", ttk.Spinbox(
            form, from_=0, to=120, textvariable=self.usage_var, width=12
        ))
        self._form_row(form, 2, "구성품", ttk.Combobox(
            form, textvariable=self.accessories_var, values=self.ACCESSORIES, state="readonly"
        ))
        self._form_row(form, 3, "예측 시점(개월 후)", ttk.Spinbox(
            form, from_=1, to=24, textvariable=self.months_var, width=12
        ))

        ttk.Button(outer, text="적정가 분석 실행", command=self.run_analysis).pack(
            fill="x", pady=14
        )

        result_box = ttk.LabelFrame(outer, text="분석 결과", padding=14)
        result_box.pack(fill="both", expand=True)
        self.result_label = ttk.Label(
            result_box,
            textvariable=self.result_var,
            justify="left",
            anchor="nw",
            wraplength=620,
        )
        self.result_label.pack(fill="both", expand=True)

        ttk.Button(outer, text="닫기", command=self.destroy).pack(anchor="e", pady=(12, 0))

    @staticmethod
    def _form_row(parent: ttk.LabelFrame, row: int, label: str, widget: tk.Widget) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 18), pady=5)
        widget.grid(row=row, column=1, sticky="ew", pady=5)
        parent.columnconfigure(1, weight=1)

    @staticmethod
    def _price(value: int | None) -> str:
        return f"{value:,}원" if value is not None else "데이터 부족"

    def run_analysis(self) -> None:
        try:
            import pandas as pd

            from feature3 import run_feature3

            frame = pd.DataFrame(self.records)
            model = self.selected.get("model")
            result = run_feature3(
                listings_df=frame,
                feature2_result=None,
                user_options={
                    "model": model,
                    "condition": self.condition_var.get(),
                    "usage_months": self.usage_var.get(),
                    "accessories": self.accessories_var.get(),
                    "storage_gb": self.selected.get("storage"),
                    "months_ahead": self.months_var.get(),
                },
                history_df=frame,
            )
        except (ImportError, ValueError, TypeError) as error:
            messagebox.showerror("분석 오류", str(error), parent=self)
            return

        summary = result["summary"]
        forecast = result["depreciation"]
        current_model = result["model_selection"]
        warnings = result["status"]["warnings"]
        lines = [
            f"현재 시장 시세   {self._price(summary['market_price'])}",
            f"맞춤형 적정가   {self._price(summary['estimated_price'])}",
            f"권장 구매가      {self._price(summary['recommended_buy_price'])}",
            f"권장 판매가      {self._price(summary['recommended_sell_price'])}",
            f"현재가 모델      {current_model['current_model_label']}",
            "",
            f"미래 예상가      {self._price(forecast['predicted_price'])}",
        ]
        if forecast["predicted_price_lower"] is not None:
            lines.append(
                "예상 가격 범위  "
                f"{self._price(forecast['predicted_price_lower'])} ~ "
                f"{self._price(forecast['predicted_price_upper'])}"
            )
        lines.extend(
            [
                f"선택 모델        {forecast['model_label'] or '데이터 부족'}",
                f"예측 신뢰도      {forecast['confidence']}",
                "",
                result["explanation"],
                "",
                result["recommendation"],
            ]
        )
        if warnings:
            lines.extend(["", "주의: " + " / ".join(warnings)])
        self.result_var.set("\n".join(lines))
        result["figure"].clear()
