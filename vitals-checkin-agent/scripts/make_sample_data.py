"""Make a synthetic test panel of 10 patients (4 weeks of data).

All names and phone numbers are fake. Each patient is built to test one
behaviour of the agent (see the 'scenario' column in patients.csv).

Run:  python scripts/make_sample_data.py
"""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

END = date(2026, 12, 5)        # last day of data (a Saturday)
DAYS = 28
rng = np.random.default_rng(7)
OUT = Path(__file__).resolve().parent.parent / "data"

patients = [
    # id, name, age, sex, lang, conditions, sbp, dbp, fbg_min, fbg_max, freq, scenario
    ("P001", "Lakshmi Devi", 58, "F", "en", "hypertension", 140, 90, 80, 130, "daily", "stable -> GREEN"),
    ("P002", "Ramesh Naidu", 66, "M", "te", "hypertension;diabetes", 140, 90, 80, 130, "daily", "BP creeping up all week -> AMBER"),
    ("P003", "Savitri Bai", 72, "F", "en", "hypertension;ckd", 130, 80, 80, 130, "daily", "BP 186/122 today -> RED"),
    ("P004", "Venkat Rao", 49, "M", "te", "diabetes", 140, 90, 80, 130, "daily", "fasting sugar 52 today -> RED"),
    ("P005", "Anjali Sharma", 61, "F", "en", "diabetes", 140, 90, 80, 130, "daily", "sugar rising all week -> AMBER"),
    ("P006", "Suresh Kumar", 70, "M", "te", "hypertension;diabetes", 140, 90, 80, 130, "daily", "stopped logging 5 days ago -> AMBER + reminders"),
    ("P007", "Padma Reddy", 55, "F", "en", "hypertension", 140, 90, 80, 130, "daily", "typo 31/80 -> AMBER recheck (fail-safe)"),
    ("P008", "Krishna Murthy", 68, "M", "en", "hypertension;heart_disease", 140, 90, 80, 130, "daily", "normal BP but chest pain -> RED"),
    ("P009", "Fatima Begum", 63, "F", "en", "hypertension", 140, 90, 80, 130, "weekly", "weekly logger, stable -> GREEN"),
    ("P010", "Gopal Yadav", 77, "M", "te", "hypertension;diabetes", 150, 90, 90, 150, "daily", "always skips Sundays -> GREEN + nudge"),
]

rows_p = []
for i, (pid, name, age, sex, lang, cond, sbp, dbp, fmin, fmax, freq, scen) in enumerate(patients):
    rows_p.append(dict(patient_id=pid, name=name, age=age, sex=sex, phone=f"+9190000000{i:02d}",
                       language=lang, conditions=cond, sbp_target_max=sbp, dbp_target_max=dbp,
                       fbg_target_min=fmin, fbg_target_max=fmax, pulse_min=60, pulse_max=100,
                       checkin_frequency=freq, asha_name=["Kamala", "Sujatha", "Rani"][i % 3],
                       asha_phone=f"+9191000000{i % 3:02d}", scenario=scen))

days = [END - timedelta(days=DAYS - 1 - k) for k in range(DAYS)]
rows_v = []


def n(sd):
    return float(rng.normal(0, sd))


def add(pid, d, s, di, p, g=None, sym=""):
    rows_v.append(dict(patient_id=pid, date=d.isoformat(),
                       systolic=None if s is None else round(s), diastolic=None if di is None else round(di),
                       pulse=None if p is None else round(p), fasting_glucose=None if g is None else round(g),
                       symptoms=sym))


for k, d in enumerate(days):
    last = k == DAYS - 1
    wk4 = k >= DAYS - 7
    j = k - (DAYS - 7)  # 0..6 in the last week

    add("P001", d, 128 + n(3), 81 + n(2), 74 + n(3))

    if wk4:
        add("P002", d, 138 + j * 3.3 + n(1), 86 + j * 1.6 + n(1), 78 + n(2), 118 + n(5))
    else:
        add("P002", d, 133 + n(3), 84 + n(2), 76 + n(3), 118 + n(6))

    if last:
        add("P003", d, 186, 122, 96, None, "headache since morning")
    else:
        add("P003", d, 127 + n(2), 78 + n(1.5), 80 + n(3))

    add("P004", d, 124 + n(3), 80 + n(2), 72 + n(3), 52 if last else 112 + n(6))

    add("P005", d, 126 + n(3), 80 + n(2), 76 + n(3), (140 + j * 12.5 + n(2)) if wk4 else 124 + n(4))

    if k < DAYS - 5 and not (d.weekday() == 6 and k > 7):
        add("P006", d, 132 + n(3), 84 + n(2), 78 + n(3), 120 + n(6))

    if last:
        add("P007", d, 31, 80, 77)  # typo: meant 131/80
    else:
        add("P007", d, 130 + n(3), 82 + n(2), 76 + n(3))

    add("P008", d, 132 + n(3), 84 + n(2), 76 + n(3), None,
        "chest pain and sweating since morning" if last else "")

    if d.weekday() == 5:  # weekly on Saturdays
        add("P009", d, 129 + n(3), 82 + n(2), 74 + n(3))

    if d.weekday() != 6:
        add("P010", d, 138 + n(4), 82 + n(2), 72 + n(3), 128 + n(8))

OUT.mkdir(exist_ok=True)
pd.DataFrame(rows_p).to_csv(OUT / "patients.csv", index=False)
pd.DataFrame(rows_v).to_csv(OUT / "vitals.csv", index=False)
print(f"wrote {len(rows_p)} patients and {len(rows_v)} readings to {OUT}")
