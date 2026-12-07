"""Step 2: work out trends for each vital sign in the review window."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _slope_per_day(dates: pd.Series, values: pd.Series) -> float | None:
    mask = values.notna()
    if mask.sum() < 3:
        return None
    x = (dates[mask] - dates[mask].min()).dt.days.to_numpy(dtype=float)
    y = values[mask].to_numpy(dtype=float)
    if np.ptp(x) == 0:
        return None
    return float(np.polyfit(x, y, 1)[0])


def _longest_streak(flags: list[bool]) -> int:
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def _trailing_streak(flags: list[bool]) -> int:
    n = 0
    for f in reversed(flags):
        if not f:
            break
        n += 1
    return n


def metric_trend(df: pd.DataFrame, col: str, lo: float | None, hi: float | None) -> dict:
    s = df[col]
    vals = s.dropna()
    if vals.empty:
        return {"count": 0}
    flags = [(hi is not None and v > hi) or (lo is not None and v < lo) for v in vals]
    return {
        "count": int(len(vals)),
        "mean": round(float(vals.mean()), 1),
        "min": float(vals.min()),
        "max": float(vals.max()),
        "latest": float(vals.iloc[-1]),
        "latest_date": df.loc[vals.index[-1], "date"].date().isoformat(),
        "slope_per_day": None if (sl := _slope_per_day(df["date"], s)) is None else round(sl, 2),
        "out_of_target": int(sum(flags)),
        "longest_streak_out": _longest_streak(flags),
        "current_streak_out": _trailing_streak(flags),
    }


def compute_trends(patient: pd.Series, window: pd.DataFrame) -> dict:
    """window = valid readings for one patient in the review window."""
    return {
        "systolic": metric_trend(window, "systolic", None, patient["sbp_target_max"]),
        "diastolic": metric_trend(window, "diastolic", None, patient["dbp_target_max"]),
        "pulse": metric_trend(window, "pulse", patient["pulse_min"], patient["pulse_max"]),
        "fasting_glucose": metric_trend(window, "fasting_glucose",
                                        patient["fbg_target_min"], patient["fbg_target_max"]),
    }
