"""Streamlit demo for the Chronic Patient Vitals Monitoring & Check-in Agent.

Run:  streamlit run app.py
"""
import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from agent import run_agent, to_json
from agent.ingest import parse_whatsapp_reading
from agent.notify import read_outbox, send_whatsapp, twilio_ready

DATA = Path(__file__).parent / "data"
COLORS = {"RED": "#d32f2f", "AMBER": "#f9a825", "GREEN": "#2e7d32"}
EMOJI = {"RED": "🔴", "AMBER": "🟠", "GREEN": "🟢"}

st.set_page_config(page_title="Vitals Check-in Agent", page_icon="🩺", layout="wide")

# ------------------------------------------------------------------ data
if "patients" not in st.session_state:
    st.session_state.patients = pd.read_csv(DATA / "patients.csv", dtype={"phone": str, "asha_phone": str})
    st.session_state.vitals = pd.read_csv(DATA / "vitals.csv")

with st.sidebar:
    st.header("⚙️ Settings")
    up_p = st.file_uploader("patients.csv (optional)", type="csv")
    up_v = st.file_uploader("vitals.csv (optional)", type="csv")
    if up_p and up_v and st.button("Load uploaded files"):
        st.session_state.patients = pd.read_csv(up_p, dtype={"phone": str, "asha_phone": str})
        st.session_state.vitals = pd.read_csv(up_v)
        st.rerun()
    if st.button("Reset to sample data"):
        for k in ["patients", "vitals"]:
            st.session_state.pop(k, None)
        st.rerun()
    max_date = pd.to_datetime(st.session_state.vitals["date"]).max().date()
    as_of = st.date_input("Review week ending on", value=max_date)
    use_llm = st.toggle("Polish messages with LLM (needs OPENAI_API_KEY)", value=False)
    auto_esc = st.toggle("Auto-escalate RED to duty doctor", value=True)
    st.caption("Sending: " + ("**Twilio WhatsApp sandbox**" if twilio_ready() else
                              "**dry run** (messages saved to outbox, no Twilio keys)"))
    st.caption("Thresholds are a demo starting point. A doctor must approve them before real use.")

# Streamlit re-runs the script on every click, so escalation is done here
# once per patient+week+alert set, not inside every run.
run = run_agent(st.session_state.patients, st.session_state.vitals, as_of=as_of,
                use_llm=use_llm, auto_escalate=False, dry_run=not twilio_ready())
results = run["results"]
sent = st.session_state.setdefault("escalated", {})
for s in results:
    if s["risk"].status != "RED":
        continue
    key = (s["patient"]["patient_id"], str(run["as_of"].date()), tuple(sorted(a.code for a in s["risk"].alerts)))
    if auto_esc and key not in sent:
        sent[key] = send_whatsapp(os.getenv("DUTY_DOCTOR_WHATSAPP", "duty-doctor"), s["doctor_message"],
                                  {"patient_id": key[0], "type": "escalation"}, force_dry_run=not twilio_ready())
    s["escalated"] = sent.get(key)
by_id = {s["patient"]["patient_id"]: s for s in results}

# ------------------------------------------------------------------ header
st.title("🩺 Chronic Patient Vitals Monitoring & Check-in Agent")
st.caption(f"Weekly review for the 7 days ending **{run['as_of'].date()}** · "
           f"{len(results)} patients · hypertension & diabetes outpatients")
c1, c2, c3, c4 = st.columns(4)
c1.metric("🔴 Red – doctor now", run["counts"]["RED"])
c2.metric("🟠 Amber – call / recheck", run["counts"]["AMBER"])
c3.metric("🟢 Green – stable", run["counts"]["GREEN"])
c4.metric("⏰ Reminders planned", sum(len(s["reminders"]) for s in results))

tab_panel, tab_patient, tab_new, tab_out, tab_how = st.tabs(
    ["📋 Panel", "👤 Patient detail", "➕ New reading", "📤 Outbox", "ℹ️ How it works"])

# ------------------------------------------------------------------ panel
with tab_panel:
    rows = []
    for s in results:
        p, r, a = s["patient"], s["risk"], s["adherence"]
        top = sorted(r.alerts, key=lambda x: {"RED": 0, "AMBER": 1}[x.level])
        rows.append({"Status": f"{EMOJI[r.status]} {r.status}", "ID": p["patient_id"], "Name": p["name"],
                     "Age": int(p["age"]), "Conditions": ", ".join(p["conditions_list"]),
                     "Top alert": top[0].text if top else "—",
                     "Adherence": f"{a['adherence_pct']}%", "Last log": a["last_log"]})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    report_md = f"# Weekly vitals report – week ending {run['as_of'].date()}\n\n" + \
        "\n\n".join("```\n" + s["summary"] + "\n```" for s in results)
    d1, d2 = st.columns(2)
    d1.download_button("⬇️ Weekly report (.md)", report_md, file_name="weekly_report.md")
    d2.download_button("⬇️ Full agent output (.json)", json.dumps(to_json(run), ensure_ascii=False, indent=2,
                                                                  default=str), file_name="agent_output.json")

# ------------------------------------------------------------------ patient detail
with tab_patient:
    pid = st.selectbox("Patient", list(by_id),
                       format_func=lambda i: f"{EMOJI[by_id[i]['risk'].status]} {i} – {by_id[i]['patient']['name']}")
    s = by_id[pid]
    p, r = s["patient"], s["risk"]
    st.markdown(f"### {EMOJI[r.status]} {p['name']} — **{r.status}**")

    hist = s["vitals_p"].copy()
    hist = hist[hist["valid"]]
    left, right = st.columns([3, 2])
    with left:
        if hist["systolic"].notna().any():
            bp = hist.melt(id_vars="date", value_vars=["systolic", "diastolic"], var_name="BP", value_name="mmHg")
            ch = alt.Chart(bp).mark_line(point=True).encode(x="date:T", y=alt.Y("mmHg:Q", scale=alt.Scale(zero=False)),
                                                           color="BP:N")
            rule = alt.Chart(pd.DataFrame({"y": [p["sbp_target_max"]]})).mark_rule(strokeDash=[4, 4],
                                                                                 color="red").encode(y="y:Q")
            st.altair_chart((ch + rule).properties(height=230, title="Blood pressure (dashed = systolic target)"),
                            width="stretch")
        if hist["fasting_glucose"].notna().any():
            g = alt.Chart(hist).mark_line(point=True, color="#6a1b9a").encode(
                x="date:T", y=alt.Y("fasting_glucose:Q", title="mg/dL", scale=alt.Scale(zero=False)))
            band = alt.Chart(pd.DataFrame({"lo": [p["fbg_target_min"]], "hi": [p["fbg_target_max"]]})).mark_rect(
                opacity=0.12, color="green").encode(y="lo:Q", y2="hi:Q")
            st.altair_chart((band + g).properties(height=200, title="Fasting sugar (green = target band)"),
                            width="stretch")
    with right:
        st.markdown("**Weekly summary**")
        st.code(s["summary"], language=None, wrap_lines=True)

    st.markdown("#### 🚨 Clinical alerts")
    if not r.alerts:
        st.success("No alerts. Readings within personal targets.")
    for a in sorted(r.alerts, key=lambda x: {"RED": 0, "AMBER": 1}[x.level]):
        (st.error if a.level == "RED" else st.warning)(f"**{a.level}** · {a.text}")

    st.markdown("#### 💬 WhatsApp check-in (edit, then approve)")
    m = s["patient_message"]
    text = st.text_area(f"To {p['name']} ({p['phone']}) · type: {m['kind']} · source: {m['note']}",
                        m["text"], height=200, key=f"msg_{pid}")
    if st.button("✅ Approve & send to patient", key=f"send_{pid}"):
        rec = send_whatsapp(p["phone"], text, {"patient_id": pid, "type": m["kind"]}, force_dry_run=not twilio_ready())
        st.success(f"Sent via {rec['channel']} · status {rec['status']}")

    if s["doctor_message"]:
        st.markdown("#### 🩺 Escalation to duty doctor")
        st.code(s["doctor_message"], language=None, wrap_lines=True)
        if s.get("escalated"):
            st.info(f"Auto-sent to duty doctor via {s['escalated']['channel']} at {s['escalated']['time']}")

    if s["reminders"]:
        st.markdown("#### ⏰ Scheduled reminders (missed check-in plan)")
        st.dataframe(pd.DataFrame(s["reminders"])[["send_at", "to", "kind", "level", "why", "text"]],
                     hide_index=True, width="stretch")

    with st.expander("🔍 Agent trace (how this decision was made)"):
        for line in s["trace"]:
            st.text(line)

# ------------------------------------------------------------------ new reading
with tab_new:
    st.markdown("Add a reading the way a patient or ASHA would send it on WhatsApp. "
                "The agent re-runs at once.")
    pid2 = st.selectbox("Patient", list(by_id), key="new_pid",
                        format_func=lambda i: f"{i} – {by_id[i]['patient']['name']}")
    date2 = st.date_input("Date", value=as_of, key="new_date")
    msg = st.text_input("WhatsApp message", "BP 150/95 pulse 82 sugar 160 feeling dizzy")
    parsed = parse_whatsapp_reading(msg)
    st.json({k: (None if pd.isna(v) else v) if not isinstance(v, str) else v for k, v in parsed.items()})
    if st.button("➕ Add reading and re-run agent"):
        row = {"patient_id": pid2, "date": str(date2), **parsed}
        st.session_state.vitals = pd.concat([st.session_state.vitals, pd.DataFrame([row])], ignore_index=True)
        st.success("Added. Open 'Patient detail' to see the new status.")
        st.rerun()

# ------------------------------------------------------------------ outbox
with tab_out:
    out = read_outbox()
    if not out:
        st.info("Nothing sent yet.")
    for rec in out:
        st.markdown(f"**{rec['time']}** → `{rec['to']}` · {rec['meta'].get('type', '')} · "
                    f"{rec['channel']} / {rec['status']}")
        st.text(rec["body"])
        st.divider()

# ------------------------------------------------------------------ how it works
with tab_how:
    st.markdown((Path(__file__).parent / "NOTES.md").read_text(encoding="utf-8"))
