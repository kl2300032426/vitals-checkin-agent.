"""The agent: a small state machine.

For each patient the state moves through these nodes:

  INGEST -> VALIDATE -> TRENDS -> ADHERENCE -> CLASSIFY -> DRAFT -> ROUTE -> SUMMARY

Every node writes to a shared `state` dict and adds a line to `trace`,
so the UI can show exactly how the agent reached its decision.
"""
from __future__ import annotations

import os
from dataclasses import asdict
from datetime import timedelta

import pandas as pd

from . import adherence as adh_mod
from . import messages as msg_mod
from . import notify
from .config import WINDOW_DAYS
from .ingest import load_patients, load_vitals
from .risk import ORDER, classify
from .trends import compute_trends


# ---------------------------------------------------------------- nodes
def node_validate(state):
    p_v = state["vitals_p"]
    win_start = state["as_of"] - timedelta(days=WINDOW_DAYS - 1)
    win = p_v[(p_v["date"] >= win_start) & (p_v["date"] <= state["as_of"])]
    state["window_all"] = win
    state["window_valid"] = win[win["valid"]]
    bad = len(win) - len(state["window_valid"])
    state["trace"].append(f"VALIDATE: {len(win)} readings in last {WINDOW_DAYS} days, {bad} rejected")
    return "TRENDS"


def node_trends(state):
    state["trends"] = compute_trends(state["patient"], state["window_valid"])
    s = state["trends"]["systolic"]
    state["trace"].append(
        "TRENDS: " + (f"SBP mean {s['mean']}, slope {s['slope_per_day']}/day" if s.get("count") else "no BP data"))
    return "ADHERENCE"


def node_adherence(state):
    a = adh_mod.compute_adherence(state["patient"], state["vitals_p"], state["as_of"])
    state["adherence"] = a
    state["reminders"] = adh_mod.plan_reminders(state["patient"], a, state["as_of"])
    state["trace"].append(f"ADHERENCE: {a['adherence_pct']}% in 4 wks, {a['missed']} missed now, "
                          f"{len(state['reminders'])} reminder(s) planned")
    return "CLASSIFY"


def node_classify(state):
    r = classify(state["patient"], state["window_all"], state["trends"], state["adherence"], state["as_of"])
    state["risk"] = r
    state["trace"].append(f"CLASSIFY: {r.status} ({len(r.alerts)} alert(s))")
    return "DRAFT"


def node_draft(state):
    p, r = state["patient"], state["risk"]
    m = msg_mod.draft_patient_message(p, r, state["trends"], state["adherence"])
    note = "template"
    if state["use_llm"]:
        m["text"], note = msg_mod.polish_with_llm(m["text"], r.status)
    m["note"] = note
    state["patient_message"] = m
    state["doctor_message"] = (msg_mod.draft_doctor_escalation(p, r, state["trends"], state["adherence"])
                               if r.status == "RED" else None)
    for job in state["reminders"]:
        job["text"] = msg_mod.draft_reminder(p, job)
    state["trace"].append(f"DRAFT: patient message '{m['kind']}' ({note})"
                          + (", doctor escalation drafted" if state["doctor_message"] else ""))
    return "ROUTE"


def node_route(state):
    """RED -> page the duty doctor automatically. Patient messages wait for a human to approve."""
    state["escalated"] = None
    if state["risk"].status == "RED" and state["auto_escalate"]:
        doc = os.getenv("DUTY_DOCTOR_WHATSAPP", "duty-doctor")
        state["escalated"] = notify.send_whatsapp(
            doc, state["doctor_message"],
            meta={"patient_id": state["patient"]["patient_id"], "type": "escalation"},
            force_dry_run=state["dry_run"])
        state["trace"].append(f"ROUTE: escalated to duty doctor via {state['escalated']['channel']}")
    else:
        state["trace"].append("ROUTE: patient message queued for ASHA/nurse approval")
    return "SUMMARY"


def node_summary(state):
    p, r, t, a = state["patient"], state["risk"], state["trends"], state["adherence"]

    def fmt(m, unit=""):
        if not m.get("count"):
            return "no data"
        arrow = ""
        if m.get("slope_per_day") is not None:
            arrow = " ↑" if m["slope_per_day"] > 1 else " ↓" if m["slope_per_day"] < -1 else " →"
        return f"avg {m['mean']:.0f}{unit} (range {m['min']:.0f}-{m['max']:.0f}, {m['count']} reading{'s' if m['count'] != 1 else ''}){arrow}"

    lines = [
        f"{p.get('name')} ({p['patient_id']}), {p.get('age', 0):.0f}y, "
        f"{', '.join(p['conditions_list']) or 'no conditions listed'} — status {r.status}",
        f"• Systolic: {fmt(t['systolic'])} | target ≤ {p['sbp_target_max']:.0f}",
        f"• Diastolic: {fmt(t['diastolic'])} | target ≤ {p['dbp_target_max']:.0f}",
        f"• Pulse: {fmt(t['pulse'])}",
        f"• Fasting sugar: {fmt(t['fasting_glucose'], ' mg/dL')} | target "
        f"{p['fbg_target_min']:.0f}-{p['fbg_target_max']:.0f}",
        f"• Check-ins: {a['logged']}/{a['expected']} in 4 weeks ({a['adherence_pct']}%), last on {a['last_log']}"
        + (f"; often misses {', '.join(a['missed_weekdays'])}" if a["missed_weekdays"] else ""),
    ]
    if r.alerts:
        lines.append("Alerts:")
        lines += [f"  [{al.level}] {al.text}" for al in sorted(r.alerts, key=lambda x: -ORDER[x.level])]
    state["summary"] = "\n".join(lines)
    state["trace"].append("SUMMARY: weekly summary written")
    return None


NODES = {"VALIDATE": node_validate, "TRENDS": node_trends, "ADHERENCE": node_adherence,
         "CLASSIFY": node_classify, "DRAFT": node_draft, "ROUTE": node_route, "SUMMARY": node_summary}


# ---------------------------------------------------------------- runner
def run_patient(patient, vitals_p, as_of, use_llm=False, auto_escalate=True, dry_run=True) -> dict:
    state = {"patient": patient, "vitals_p": vitals_p, "as_of": as_of, "use_llm": use_llm,
             "auto_escalate": auto_escalate, "dry_run": dry_run,
             "trace": [f"INGEST: {len(vitals_p)} total readings for {patient['patient_id']}"]}
    node = "VALIDATE"
    while node:
        node = NODES[node](state)
    return state


def run_agent(patients_src, vitals_src, as_of=None, use_llm=False, auto_escalate=True, dry_run=True) -> dict:
    patients = load_patients(patients_src)
    vitals = load_vitals(vitals_src)
    as_of = pd.Timestamp(as_of).normalize() if as_of is not None else vitals["date"].max()
    vitals = vitals[vitals["date"] <= as_of]
    results = []
    for _, p in patients.iterrows():
        vp = vitals[vitals["patient_id"] == p["patient_id"]]
        results.append(run_patient(p, vp, as_of, use_llm, auto_escalate, dry_run))
    results.sort(key=lambda s: (-ORDER[s["risk"].status], s["patient"]["patient_id"]))
    counts = {k: sum(1 for s in results if s["risk"].status == k) for k in ["RED", "AMBER", "GREEN"]}
    return {"as_of": as_of, "results": results, "counts": counts, "patients": patients, "vitals": vitals}


def to_json(run: dict) -> dict:
    """Plain JSON version, for the API."""
    out = []
    for s in run["results"]:
        p = s["patient"]
        out.append({
            "patient_id": p["patient_id"], "name": p.get("name"), "status": s["risk"].status,
            "alerts": [asdict(a) for a in s["risk"].alerts],
            "needs_recheck": s["risk"].needs_recheck,
            "trends": s["trends"], "adherence": s["adherence"],
            "weekly_summary": s["summary"],
            "patient_message": s["patient_message"],
            "doctor_escalation": s["doctor_message"],
            "reminders": s["reminders"], "trace": s["trace"],
        })
    return {"as_of": run["as_of"].date().isoformat(), "counts": run["counts"], "patients": out}
