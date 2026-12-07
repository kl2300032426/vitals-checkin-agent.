"""Step 3: classify each patient as GREEN, AMBER or RED.

Design rule: when in doubt, go UP a level, never down.
- Bad data (typo, missing log) can never give GREEN.
- Any red-flag symptom gives RED, even if numbers look fine.
- Rules are plain Python, not an LLM, so every decision can be explained.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

import pandas as pd

from .config import (AMBER, HIGH_RISK_CONDITIONS, HIGH_RISK_SUSTAINED,
                     MIN_READINGS_FOR_GREEN, RED, RED_FLAG_SYMPTOMS)

ORDER = {"GREEN": 0, "AMBER": 1, "RED": 2}
RECENT_DAYS = 3  # a dangerous single reading counts as "current" for this long


@dataclass
class Alert:
    level: str      # RED / AMBER
    code: str
    text: str
    date: str | None = None
    detail: str | None = None   # short human text, e.g. "BP 31/80"


@dataclass
class RiskResult:
    status: str = "GREEN"
    alerts: list[Alert] = field(default_factory=list)
    needs_recheck: bool = False
    data_ok: bool = True

    def add(self, level, code, text, date=None, detail=None):
        self.alerts.append(Alert(level, code, text, date, detail))
        if ORDER[level] > ORDER[self.status]:
            self.status = level

    @property
    def reasons(self) -> list[str]:
        return [a.text for a in sorted(self.alerts, key=lambda a: -ORDER[a.level])]


def _reading_text(row) -> str:
    parts = []
    if not pd.isna(row["systolic"]) or not pd.isna(row["diastolic"]):
        f = lambda v: "?" if pd.isna(v) else f"{v:g}"  # noqa: E731
        parts.append(f"BP {f(row['systolic'])}/{f(row['diastolic'])}")
    if not pd.isna(row["pulse"]):
        parts.append(f"pulse {row['pulse']:g}")
    if not pd.isna(row["fasting_glucose"]):
        parts.append(f"sugar {row['fasting_glucose']:g}")
    return ", ".join(parts) or "empty message"


def _find_symptom_flags(text: str) -> list[str]:
    t = text.lower()
    return [w for w in RED_FLAG_SYMPTOMS if w in t]


def classify(patient: pd.Series, window_all: pd.DataFrame, trends: dict,
             adherence: dict, as_of: pd.Timestamp) -> RiskResult:
    r = RiskResult()
    conds = set(patient["conditions_list"])
    valid = window_all[window_all["valid"]]
    recent_cut = as_of - timedelta(days=RECENT_DAYS - 1)

    # ---- 1. Red-flag symptoms (always checked, even on invalid rows) ----
    for _, row in window_all[window_all["date"] >= recent_cut].iterrows():
        hits = _find_symptom_flags(row["symptoms"])
        if hits:
            r.add("RED", "SYMPTOM", f"Red-flag symptom reported: '{row['symptoms']}'",
                  row["date"].date().isoformat())

    # ---- 2. Dangerous single readings ----
    for _, row in valid.iterrows():
        d = row["date"].date().isoformat()
        is_recent = row["date"] >= recent_cut
        lvl = "RED" if is_recent else "AMBER"
        old = "" if is_recent else " (earlier this week, doctor should review)"
        s, dia, p, g = row["systolic"], row["diastolic"], row["pulse"], row["fasting_glucose"]
        if s >= RED["sbp_crisis"] or dia >= RED["dbp_crisis"]:
            r.add(lvl, "BP_CRISIS", f"BP {s:.0f}/{dia:.0f} is in the crisis range (>=180/120){old}", d)
        if s < RED["sbp_low"]:
            r.add(lvl, "BP_LOW", f"Systolic BP {s:.0f} is dangerously low (<90){old}", d)
        if g < RED["fbg_low_severe"]:
            r.add(lvl, "HYPO_SEVERE", f"Fasting sugar {g:.0f} mg/dL - severe low sugar (<54){old}", d)
        elif g < AMBER["fbg_low"]:
            r.add("AMBER", "HYPO", f"Fasting sugar {g:.0f} mg/dL - low sugar (<70)", d)
        if g >= RED["fbg_high_severe"]:
            r.add(lvl, "HYPER_SEVERE", f"Fasting sugar {g:.0f} mg/dL - very high (>=300){old}", d)
        elif g >= AMBER["fbg_high"]:
            r.add("AMBER", "HYPER", f"Fasting sugar {g:.0f} mg/dL - high (>=250)", d)
        if p < RED["pulse_low"] or p > RED["pulse_high"]:
            r.add(lvl, "PULSE_EXTREME", f"Pulse {p:.0f} is outside the safe range (45-130){old}", d)
        if (patient["age"] >= AMBER["elderly_age"] and RED["sbp_low"] <= s < AMBER["elderly_sbp_low"]):
            r.add("AMBER", "ELDERLY_LOW_BP", f"Systolic {s:.0f} is low for age {patient['age']:.0f} (fall risk)", d)

    # ---- 3. Sustained high BP (multi-day trend) ----
    high_risk = bool(conds & HIGH_RISK_CONDITIONS)
    sbp_lim = HIGH_RISK_SUSTAINED["sbp"] if high_risk else AMBER["sustained_sbp"]
    dbp_lim = HIGH_RISK_SUSTAINED["dbp"] if high_risk else AMBER["sustained_dbp"]
    bp = valid.dropna(subset=["systolic"])
    run = 0
    for _, row in bp.iterrows():
        run = run + 1 if (row["systolic"] >= sbp_lim or row["diastolic"] >= dbp_lim) else 0
    if run >= AMBER["sustained_n"]:
        why = " (high-risk: " + ", ".join(sorted(conds & HIGH_RISK_CONDITIONS)) + ")" if high_risk else ""
        r.add("RED", "BP_SUSTAINED",
              f"BP >= {sbp_lim}/{dbp_lim} on the last {run} readings in a row{why}")

    # ---- 4. Drift against the patient's own targets ----
    sys_t, dia_t, g_t, p_t = (trends["systolic"], trends["diastolic"],
                              trends["fasting_glucose"], trends["pulse"])
    for name, t, label in [("BP", sys_t, "systolic BP"), ("BP", dia_t, "diastolic BP"),
                           ("SUGAR", g_t, "fasting sugar"), ("PULSE", p_t, "pulse")]:
        if not t.get("count"):
            continue
        if t["current_streak_out"] >= AMBER["streak_n"]:
            r.add("AMBER", f"{name}_STREAK",
                  f"{label[0].upper() + label[1:]} out of personal target on the last {t['current_streak_out']} readings")
        elif t["out_of_target"] >= AMBER["above_target_n"]:
            r.add("AMBER", f"{name}_OFF_TARGET",
                  f"{label[0].upper() + label[1:]} out of target on {t['out_of_target']} of {t['count']} readings this week")

    if sys_t.get("slope_per_day") is not None and sys_t["slope_per_day"] >= AMBER["sbp_slope_per_day"] \
            and sys_t["latest"] > patient["sbp_target_max"]:
        r.add("AMBER", "BP_RISING", f"Systolic BP rising about {sys_t['slope_per_day']:.1f} mmHg/day "
                                    f"(now {sys_t['latest']:.0f}, target <= {patient['sbp_target_max']:.0f})")
    if g_t.get("slope_per_day") is not None and g_t["slope_per_day"] >= AMBER["fbg_slope_per_day"] \
            and g_t["latest"] > patient["fbg_target_max"]:
        r.add("AMBER", "SUGAR_RISING", f"Fasting sugar rising about {g_t['slope_per_day']:.1f} mg/dL/day "
                                       f"(now {g_t['latest']:.0f}, target <= {patient['fbg_target_max']:.0f})")

    # ---- 5. Data quality: fail safe, never GREEN on bad or missing data ----
    bad = window_all[~window_all["valid"]]
    if not bad.empty:
        r.needs_recheck = True
        r.data_ok = False
        last_bad = bad.iloc[-1]
        r.add("AMBER", "DATA_ERROR",
              f"Reading on {last_bad['date'].date()} looks wrong ({'; '.join(last_bad['issues'])}). "
              "Not used. Ask patient to measure again.", last_bad["date"].date().isoformat(),
              detail=_reading_text(last_bad))

    freq = patient["checkin_frequency"]
    if adherence.get("missed", 0) >= 1:
        r.data_ok = False
        r.add("AMBER", "MISSED_LOG",
              f"No reading for {adherence['days_since_last']} days ({adherence['missed']} check-in(s) missed)")
    if len(valid) < MIN_READINGS_FOR_GREEN[freq]:
        r.data_ok = False
        r.add("AMBER", "LOW_DATA",
              f"Only {len(valid)} usable reading(s) this week - not enough to confirm the patient is stable")

    # Diabetic but no sugar readings at all -> cannot judge sugar control.
    if "diabetes" in conds and not g_t.get("count") and len(valid) > 0:
        r.add("AMBER", "NO_SUGAR", "Patient has diabetes but sent no sugar readings this week")

    return r
