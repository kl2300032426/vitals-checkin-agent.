"""Extra credit: spot missed check-ins and plan reminders.

Looks at the last 28 days of logs, finds:
- how many check-ins were expected vs. sent (adherence %)
- how many days since the last log, and how many check-ins are missed now
- weekdays the patient usually misses (e.g. always skips Sunday)
Then it builds a reminder schedule that gets stronger with each miss.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta

import pandas as pd

from .config import CHECKIN_INTERVAL

LOOKBACK_DAYS = 28
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def compute_adherence(patient: pd.Series, vitals_p: pd.DataFrame, as_of: pd.Timestamp) -> dict:
    freq = patient["checkin_frequency"]
    interval = CHECKIN_INTERVAL[freq]
    start = as_of - timedelta(days=LOOKBACK_DAYS - 1)
    hist = vitals_p[(vitals_p["date"] >= start) & (vitals_p["date"] <= as_of)]
    logged_days = set(hist["date"].dt.normalize())

    # If the patient joined recently, only count days since their first log.
    first = vitals_p["date"].min() if not vitals_p.empty else as_of
    eff_start = max(start, first)
    span = (as_of - eff_start).days + 1
    expected = max(1, span // interval)
    if freq == "daily":
        actual = len(logged_days)
    else:  # weekly: count weeks with at least one log
        actual = len({(d - eff_start).days // 7 for d in logged_days})
    pct = round(100 * min(actual, expected) / expected)

    last = vitals_p["date"].max() if not vitals_p.empty else None
    days_since = (as_of - last).days if last is not None else None
    missed = (days_since // interval) if days_since is not None else expected

    # Weekday pattern (daily patients only)
    pattern = []
    if freq == "daily" and span >= 14:
        all_days = pd.date_range(eff_start, as_of, freq="D")
        miss_days = [d for d in all_days if d not in logged_days]
        counts = pd.Series([d.weekday() for d in miss_days]).value_counts() if miss_days else pd.Series(dtype=int)
        weeks = span / 7
        for wd, n in counts.items():
            if n >= 2 and n / weeks >= 0.5:
                pattern.append(WEEKDAYS[int(wd)])

    return {
        "frequency": freq,
        "expected": int(expected),
        "logged": int(min(actual, expected)),
        "adherence_pct": int(pct),
        "last_log": None if last is None else last.date().isoformat(),
        "days_since_last": days_since,
        "missed": int(missed),
        "missed_weekdays": pattern,
    }


def plan_reminders(patient: pd.Series, adh: dict, as_of: pd.Timestamp, now: datetime | None = None) -> list[dict]:
    """Return reminder jobs. Times are local (IST)."""
    jobs = []
    base = (as_of + timedelta(days=1)).date()
    hour = int(patient.get("preferred_hour", 8) or 8) if "preferred_hour" in patient else 8
    at = lambda d, h: datetime.combine(d, time(h, 0)).isoformat(timespec="minutes")  # noqa: E731
    missed = adh["missed"]

    if missed >= 1:
        jobs.append({"send_at": at(base, hour), "to": "patient", "kind": "missed_reminder",
                     "level": 1, "why": f"{missed} check-in(s) missed"})
    if missed >= 2:
        jobs.append({"send_at": at(base, 18), "to": "patient", "kind": "missed_reminder",
                     "level": 2, "why": "second reminder the same evening"})
        jobs.append({"send_at": at(base, 10), "to": "asha", "kind": "asha_followup",
                     "level": 2, "why": f"{missed} check-ins missed, please phone them"})
    if missed >= 3:
        jobs.append({"send_at": at(base, 9), "to": "asha", "kind": "asha_home_visit",
                     "level": 3, "why": f"{missed} check-ins missed, home visit and measure vitals"})

    # Pre-emptive nudges on weekdays the patient usually forgets.
    for wd in adh.get("missed_weekdays", []):
        target = WEEKDAYS.index(wd)
        d = base
        while d.weekday() != target:
            d += timedelta(days=1)
        if any(j["to"] == "patient" and j["send_at"] == at(d, hour) for j in jobs):
            continue  # already reminding that morning
        jobs.append({"send_at": at(d, hour), "to": "patient", "kind": "pattern_nudge",
                     "level": 1, "why": f"usually misses on {wd}"})

    # Low adherence overall -> one weekly encouragement.
    if adh["adherence_pct"] < 60 and missed == 0:
        jobs.append({"send_at": at(base, hour), "to": "patient", "kind": "encourage",
                     "level": 1, "why": f"adherence only {adh['adherence_pct']}% in last 4 weeks"})

    return sorted(jobs, key=lambda j: j["send_at"])
