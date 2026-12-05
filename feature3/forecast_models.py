"""작은 시계열을 위한 결정적(deterministic) 예측 모델 선택기.

복잡한 모델 하나를 고정하지 않고 최근값, 선형 추세, Theil-Sen 강건 추세,
감쇠 추세를 rolling-origin 방식으로 비교한다.
"""

from __future__ import annotations

from dataclasses import dataclass
import numpy as np


MODEL_LABELS = {
    "naive_last": "최근값 유지",
    "linear_trend": "선형 추세",
    "robust_trend": "강건 추세(Theil-Sen)",
    "damped_trend": "감쇠 강건 추세",
}


@dataclass(frozen=True)
class ModelSelection:
    name: str
    label: str
    cv_mae: float
    cv_error_rate: float
    model_scores: dict[str, dict[str, float]]
    cv_errors: tuple[float, ...]
    slope: float
    intercept: float


def _linear_parameters(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    if len(y) < 2 or np.allclose(x, x[0]):
        return 0.0, float(y[-1])
    slope, intercept = np.polyfit(x, y, 1)
    return float(slope), float(intercept)


def _theil_sen_parameters(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """단변량 Theil-Sen: 모든 유효한 두 점 기울기의 중앙값."""

    slopes: list[float] = []
    for left in range(len(x) - 1):
        for right in range(left + 1, len(x)):
            delta = float(x[right] - x[left])
            if not np.isclose(delta, 0.0):
                slopes.append(float((y[right] - y[left]) / delta))
    slope = float(np.median(slopes)) if slopes else 0.0
    intercept = float(np.median(y - slope * x))
    return slope, intercept


def _predict_one(
    name: str,
    train_x: np.ndarray,
    train_y: np.ndarray,
    target_x: float,
    damping: float = 0.85,
) -> float:
    if name == "naive_last":
        return float(train_y[-1])

    if name == "linear_trend":
        slope, _ = _linear_parameters(train_x, train_y)
    else:
        slope, _ = _theil_sen_parameters(train_x, train_y)

    gap = max(float(target_x - train_x[-1]), 0.0)
    if name == "damped_trend" and gap > 0:
        whole_months = max(int(round(gap)), 1)
        movement = slope * sum(damping**step for step in range(whole_months))
        return float(train_y[-1] + movement)
    return float(train_y[-1] + slope * gap)


def _rolling_errors(
    name: str,
    x: np.ndarray,
    y: np.ndarray,
    min_train_size: int,
    evaluation_horizon: int,
) -> np.ndarray:
    errors = []
    for origin in range(min_train_size, len(y)):
        end = min(len(y), origin + evaluation_horizon)
        for index in range(origin, end):
            prediction = _predict_one(name, x[:origin], y[:origin], float(x[index]))
            errors.append(float(y[index] - prediction))
    return np.asarray(errors, dtype=float)


def _parameters(name: str, x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    if name == "naive_last":
        return 0.0, float(y[-1])
    if name == "linear_trend":
        return _linear_parameters(x, y)
    return _theil_sen_parameters(x, y)


def select_forecast_model(
    x: np.ndarray,
    y: np.ndarray,
    *,
    min_train_size: int = 3,
    evaluation_horizon: int = 1,
    forced_model: str | None = None,
) -> ModelSelection:
    """미래 누출 없이 후보 모델별 한 단계 예측 오차를 비교한다."""

    names = ("naive_last", "linear_trend", "robust_trend", "damped_trend")
    baseline = max(float(np.median(np.abs(y))), 1.0)
    score_rows: dict[str, dict[str, float]] = {}
    errors_by_model: dict[str, np.ndarray] = {}

    for name in names:
        errors = _rolling_errors(
            name,
            x,
            y,
            min_train_size,
            max(int(evaluation_horizon), 1),
        )
        errors_by_model[name] = errors
        mae = float(np.mean(np.abs(errors))) if len(errors) else float("inf")
        score_rows[name] = {
            "mae": round(mae, 2),
            "error_rate": round(mae / baseline, 6),
        }

    best_mae = min(row["mae"] for row in score_rows.values())
    # 차이가 시장가의 0.2%보다 작다면 더 단순한 모델을 택해 과적합을 피한다.
    tolerance = max(100.0, baseline * 0.002, best_mae * 0.05)
    eligible = {
        name for name, row in score_rows.items() if row["mae"] <= best_mae + tolerance
    }
    simplicity_order = ("naive_last", "robust_trend", "damped_trend", "linear_trend")
    if forced_model is not None and forced_model not in names:
        raise ValueError(f"Unknown forced model: {forced_model}")
    selected = forced_model or next(name for name in simplicity_order if name in eligible)
    slope, intercept = _parameters(selected, x, y)
    errors = errors_by_model[selected]
    mae = float(np.mean(np.abs(errors))) if len(errors) else 0.0

    return ModelSelection(
        name=selected,
        label=MODEL_LABELS[selected],
        cv_mae=round(mae, 2),
        cv_error_rate=round(mae / baseline, 6),
        model_scores=score_rows,
        cv_errors=tuple(float(error) for error in errors),
        slope=float(slope),
        intercept=float(intercept),
    )


def predict_future(
    selection: ModelSelection,
    x: np.ndarray,
    y: np.ndarray,
    future_x: np.ndarray,
) -> np.ndarray:
    return np.asarray(
        [_predict_one(selection.name, x, y, float(target)) for target in future_x],
        dtype=float,
    )


def candidate_future_predictions(
    x: np.ndarray,
    y: np.ndarray,
    future_x: np.ndarray,
) -> dict[str, np.ndarray]:
    """모델 선택 자체의 불확실성을 계산하기 위한 후보별 미래값."""

    return {
        name: np.asarray(
            [_predict_one(name, x, y, float(target)) for target in future_x],
            dtype=float,
        )
        for name in MODEL_LABELS
    }


def fitted_values(selection: ModelSelection, x: np.ndarray, y: np.ndarray) -> np.ndarray | None:
    """R² 표시용 학습 적합값. 최근값 모델에는 R²를 사용하지 않는다."""

    if selection.name == "naive_last":
        return None
    return selection.slope * x + selection.intercept
