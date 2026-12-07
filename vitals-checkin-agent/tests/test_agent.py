"""Run:  pytest -q"""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from agent import run_agent
from agent.ingest import parse_whatsapp_reading
from agent.messages import T, is_safe_message

DATA = Path(__file__).resolve().parent.parent / "data"
END = date(2026, 12, 5)


@pytest.fixture(scope="module")
def sample():
    run = run_agent(DATA / "patients.csv", DATA / "vitals.csv", dry_run=True, auto_escalate=False)
    return {s["patient"]["patient_id"]: s for s in run["results"]}


def P(**kw):
    base = dict(patient_id="T1", name="Test Person", age=60, sex="F", phone="+910000000000",
                conditions="hypertension;diabetes", sbp_target_max=140, dbp_target_max=90,
                fbg_target_min=80, fbg_target_max=130, pulse_min=60, pulse_max=100,
                checkin_frequency="daily", language="en", asha_name="Kamala")
    base.update(kw)
    return [base]


def days(n, **vals):
    """n daily readings ending on END, all with the same values."""
    return [dict(patient_id="T1", date=(END - timedelta(days=n - 1 - i)).isoformat(), **vals) for i in range(n)]


def status(patients, vitals):
    s = run_agent(patients, vitals, dry_run=True, auto_escalate=False)["results"][0]
    return s["risk"].status, {a.code for a in s["risk"].alerts}, s


# ---------- the 10 sample scenarios ----------
@pytest.mark.parametrize("pid,expected", [
    ("P001", "GREEN"), ("P002", "AMBER"), ("P003", "RED"), ("P004", "RED"), ("P005", "AMBER"),
    ("P006", "AMBER"), ("P007", "AMBER"), ("P008", "RED"), ("P009", "GREEN"), ("P010", "GREEN"),
])
def test_sample_panel(sample, pid, expected):
    assert sample[pid]["risk"].status == expected


def test_red_has_doctor_escalation(sample):
    for pid in ["P003", "P004", "P008"]:
        assert sample[pid]["doctor_message"] and "URGENT" in sample[pid]["doctor_message"]
    assert sample["P001"]["doctor_message"] is None


# ---------- single rules ----------
def test_stable_is_green():
    st, codes, _ = status(P(), days(7, systolic=128, diastolic=80, pulse=72, fasting_glucose=110))
    assert st == "GREEN" and not codes


def test_crisis_bp_is_red():
    v = days(6, systolic=130, diastolic=82, pulse=72, fasting_glucose=110) + \
        [dict(patient_id="T1", date=(END + timedelta(days=1)).isoformat(), systolic=182, diastolic=100, pulse=80)]
    st, codes, _ = status(P(), v)
    assert st == "RED" and "BP_CRISIS" in codes


def test_old_crisis_reading_is_amber_not_red():
    v = [dict(patient_id="T1", date=(END - timedelta(days=6)).isoformat(), systolic=185, diastolic=100, pulse=80)] + \
        days(5, systolic=130, diastolic=82, pulse=72, fasting_glucose=110)
    st, codes, _ = status(P(), v)
    assert st == "AMBER" and "BP_CRISIS" in codes


def test_hypoglycaemia():
    assert status(P(), days(7, systolic=128, diastolic=80, pulse=72, fasting_glucose=50))[0] == "RED"
    st, codes, _ = status(P(), days(7, systolic=128, diastolic=80, pulse=72, fasting_glucose=65))
    assert st == "AMBER" and "HYPO" in codes


def test_sustained_high_bp_red_and_lower_bar_for_ckd():
    v = days(7, systolic=162, diastolic=96, pulse=72, fasting_glucose=110)
    assert status(P(), v)[0] == "RED"
    v2 = days(7, systolic=152, diastolic=88, pulse=72, fasting_glucose=110)
    assert status(P(), v2)[0] == "AMBER"                                     # normal patient
    assert status(P(conditions="hypertension;ckd"), v2)[0] == "RED"          # CKD patient


def test_symptom_overrides_normal_numbers():
    v = days(7, systolic=128, diastolic=80, pulse=72, fasting_glucose=110, symptoms="")
    v[-1]["symptoms"] = "feeling breathless at night"
    st, codes, _ = status(P(), v)
    assert st == "RED" and "SYMPTOM" in codes


# ---------- fail-safe behaviour ----------
def test_typo_never_triggers_false_red_and_asks_recheck():
    v = days(7, systolic=128, diastolic=80, pulse=72, fasting_glucose=110)
    v[-1].update(systolic=31, diastolic=80)   # typo for 131/80
    st, codes, s = status(P(), v)
    assert st == "AMBER" and "DATA_ERROR" in codes and "BP_LOW" not in codes
    assert s["patient_message"]["kind"] == "recheck"


def test_impossible_high_value_not_trusted():
    v = days(7, systolic=128, diastolic=80, pulse=72, fasting_glucose=110)
    v[-1].update(fasting_glucose=1100)
    st, codes, _ = status(P(), v)
    assert st == "AMBER" and "DATA_ERROR" in codes


def test_no_data_is_never_green():
    st, codes, _ = status(P(), days(2, systolic=120, diastolic=80, pulse=70, fasting_glucose=100))
    assert st == "AMBER" and "LOW_DATA" in codes


def test_missed_logs_trigger_reminders_and_asha():
    v = days(10, systolic=128, diastolic=80, pulse=72, fasting_glucose=110)[:-4]  # stop 4 days early
    run = run_agent(P(), v, as_of=END, dry_run=True, auto_escalate=False)
    s = run["results"][0]
    kinds = [j["kind"] for j in s["reminders"]]
    assert s["adherence"]["missed"] == 4
    assert "missed_reminder" in kinds and "asha_home_visit" in kinds


def test_weekly_patient_not_flagged_for_daily_gaps():
    v = [dict(patient_id="T1", date=(END - timedelta(days=7 * i)).isoformat(),
              systolic=126, diastolic=80, pulse=70) for i in range(4)]
    st, _, s = status(P(checkin_frequency="weekly", conditions="hypertension"), v)
    assert st == "GREEN" and s["adherence"]["missed"] == 0


# ---------- messages ----------
def test_templates_pass_safety_gate():
    for lang in T:
        red = T[lang]["RED"].format(name="A", clinic="C", emergency="108", asha="K", hypo_line="")
        assert is_safe_message(red, "RED")[0]


def test_safety_gate_blocks_dose_advice():
    assert not is_safe_message("Please increase your metformin dose to 1000 mg. Call 108.", "AMBER")[0]
    assert not is_safe_message("You're fine, no need to see the doctor.", "GREEN")[0]
    assert not is_safe_message("Your BP is high, take rest.", "RED")[0]   # missing 108


def test_telugu_message_for_telugu_patient(sample):
    assert "నమస్తే" in sample["P002"]["patient_message"]["text"]


# ---------- WhatsApp parsing ----------
def test_parse_whatsapp():
    r = parse_whatsapp_reading("BP 150/95 pulse 82 sugar 160 feeling dizzy")
    assert (r["systolic"], r["diastolic"], r["pulse"], r["fasting_glucose"]) == (150, 95, 82, 160)
    assert "dizzy" in r["symptoms"]
    r2 = parse_whatsapp_reading("130/85")
    assert r2["systolic"] == 130 and pd.isna(r2["fasting_glucose"])
