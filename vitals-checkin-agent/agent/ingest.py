"""Step 1 of the agent: load and clean the input data.

Every row is checked. Bad rows are NOT dropped silently. They are kept
with a list of issues, so the agent can ask the patient to recheck.
"""
from __future__ import annotations

import re
from typing import Iterable

import numpy as np
import pandas as pd

from .config import PLAUSIBLE

VITAL_COLS = ["systolic", "diastolic", "pulse", "fasting_glucose"]

PATIENT_DEFAULTS = {
    "sbp_target_max": 140, "dbp_target_max": 90,
    "fbg_target_min": 80, "fbg_target_max": 130,
    "pulse_min": 60, "pulse_max": 100,
    "checkin_frequency": "daily", "language": "en",
    "conditions": "", "phone": "", "asha_name": "", "asha_phone": "",
}


def _split_conditions(value) -> list[str]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return []
    parts = re.split(r"[;,|]", str(value))
    return [p.strip().lower().replace(" ", "_") for p in parts if p.strip()]


def load_patients(src) -> pd.DataFrame:
    """Accepts a CSV path, file object, list of dicts or a DataFrame."""
    df = _to_df(src)
    df.columns = [c.strip().lower() for c in df.columns]
    if "patient_id" not in df.columns:
        raise ValueError("patients file needs a 'patient_id' column")
    for col, default in PATIENT_DEFAULTS.items():
        if col not in df.columns:
            df[col] = default
        df[col] = df[col].fillna(default)
    df["patient_id"] = df["patient_id"].astype(str).str.strip()
    df["conditions_list"] = df["conditions"].apply(_split_conditions)
    df["checkin_frequency"] = df["checkin_frequency"].str.lower().str.strip()
    df.loc[~df["checkin_frequency"].isin(["daily", "weekly"]), "checkin_frequency"] = "daily"
    if "age" in df.columns:
        df["age"] = pd.to_numeric(df["age"], errors="coerce")
    else:
        df["age"] = np.nan
    return df


def load_vitals(src) -> pd.DataFrame:
    df = _to_df(src)
    df.columns = [c.strip().lower() for c in df.columns]
    for col in ["patient_id", "date"]:
        if col not in df.columns:
            raise ValueError(f"vitals file needs a '{col}' column")
    for col in VITAL_COLS:
        if col not in df.columns:
            df[col] = np.nan
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if "symptoms" not in df.columns:
        df["symptoms"] = ""
    df["symptoms"] = df["symptoms"].fillna("").astype(str)
    df["patient_id"] = df["patient_id"].astype(str).str.strip()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    df = df.dropna(subset=["date"]).sort_values(["patient_id", "date"]).reset_index(drop=True)
    issues = df.apply(validate_row, axis=1)
    df["issues"] = issues
    df["valid"] = df["issues"].apply(lambda x: len(x) == 0)
    return df


def validate_row(row) -> list[str]:
    """Return a list of problems with one reading (empty list = fine)."""
    problems = []
    for col, (lo, hi) in PLAUSIBLE.items():
        v = row.get(col)
        if v is not None and not pd.isna(v) and not (lo <= v <= hi):
            problems.append(f"{col}={v:g} is outside the possible range {lo}-{hi}")
    s, d = row.get("systolic"), row.get("diastolic")
    if not pd.isna(s) and not pd.isna(d) and s <= d:
        problems.append(f"systolic ({s:g}) is not higher than diastolic ({d:g})")
    if (pd.isna(s)) != (pd.isna(d)):
        problems.append("only one BP number was given")
    if all(pd.isna(row.get(c)) for c in VITAL_COLS) and not str(row.get("symptoms", "")).strip():
        problems.append("empty submission")
    return problems


def _to_df(src) -> pd.DataFrame:
    if isinstance(src, pd.DataFrame):
        return src.copy()
    if isinstance(src, Iterable) and not isinstance(src, (str, bytes)) and not hasattr(src, "read"):
        return pd.DataFrame(list(src))
    return pd.read_csv(src, dtype={"patient_id": str, "phone": str, "asha_phone": str})


# ---------- WhatsApp text -> reading ----------
_BP = re.compile(r"(?:bp\s*[:=-]?\s*)?(\d{2,3})\s*/\s*(\d{2,3})", re.I)
_PULSE = re.compile(r"(?:pulse|pr|hr|p)\s*[:=-]?\s*(\d{2,3})", re.I)
_SUGAR = re.compile(r"(?:sugar|fbs|fbg|glucose|s)\s*[:=-]?\s*(\d{2,3})", re.I)


def parse_whatsapp_reading(text: str) -> dict:
    """Turn a free-text WhatsApp message into a vitals row.

    Example: "BP 150/95 pulse 82 sugar 160 feeling dizzy"
    """
    out = {"systolic": np.nan, "diastolic": np.nan, "pulse": np.nan,
           "fasting_glucose": np.nan, "symptoms": ""}
    rest = text
    m = _BP.search(rest)
    if m:
        out["systolic"], out["diastolic"] = float(m.group(1)), float(m.group(2))
        rest = rest[:m.start()] + " " + rest[m.end():]
    m = _PULSE.search(rest)
    if m:
        out["pulse"] = float(m.group(1))
        rest = rest[:m.start()] + " " + rest[m.end():]
    m = _SUGAR.search(rest)
    if m:
        out["fasting_glucose"] = float(m.group(1))
        rest = rest[:m.start()] + " " + rest[m.end():]
    leftover = re.sub(r"\b(bp|pulse|sugar|fbs|fbg|glucose)\b", " ", rest, flags=re.I)
    leftover = re.sub(r"[^a-zA-Z' ]", " ", leftover)
    out["symptoms"] = re.sub(r"\s+", " ", leftover).strip()
    return out
