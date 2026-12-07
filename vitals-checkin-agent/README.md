# 🩺 Chronic Patient Vitals Monitoring & Check-in Agent

An AI agent for Primary Health Centres. It watches hypertensive and diabetic outpatients **between** their monthly visits, so that BP or sugar drift is caught **before** it becomes an emergency.

**Users:** ASHA workers, general physicians, chronic-care nurses.

**Input:** patient vitals over time (BP, pulse, fasting sugar), age, personal target ranges, comorbidities.
**Output:** weekly trend summary · clinical alerts · Green/Amber/Red status · ready-to-send WhatsApp check-ins · urgent escalation to the duty doctor · missed-log reminder schedule.

- 💻 **GitHub:** https://github.com/kl2300032426/vitals-checkin-agent
- 🔗 **Live demo:** https://vitals-checkin-agent-zeclayqvi5lhgbgzquzerd.streamlit.app/
- 🎥 **Demo video:** https://youtu.be/VvBzk9Rq_3g

---

## Features

| Requirement | Where |
|---|---|
| Ingest daily/weekly BP, pulse, fasting sugar (CSV, JSON API, or WhatsApp text) | `agent/ingest.py`, `api.py` |
| Track against personal targets, find dangerous multi-day trends | `agent/trends.py`, `agent/risk.py` |
| Green / Amber / Red classification with reasons | `agent/risk.py`, `agent/config.py` |
| Friendly check-in messages (English + Telugu), doctor escalation (SBAR) | `agent/messages.py` |
| WhatsApp sending (Twilio sandbox, or dry-run outbox) | `agent/notify.py` |
| ⭐ Extra credit: missed check-in patterns + automatic reminder schedule | `agent/adherence.py` |
| Agent state machine with a visible trace | `agent/graph.py` |
| Streamlit dashboard | `app.py` |
| FastAPI service + Twilio webhook | `api.py` |
| 26 tests | `tests/test_agent.py` |

## Quick start

```bash
git clone https://github.com/kl2300032426/vitals-checkin-agent.git
cd vitals-checkin-agent
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

streamlit run app.py          # dashboard  -> http://localhost:8501
pytest -q                     # run the tests
uvicorn api:app --reload      # optional API -> http://127.0.0.1:8000/docs
```

No API keys are needed. Without keys, messages are saved to `outbox/outbox.jsonl` (dry run).

### Optional settings (`.env.example`)
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` → real WhatsApp sandbox sending.
- `DUTY_DOCTOR_WHATSAPP` → number that gets RED escalations.
- `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`, `LLM_MODEL`) → LLM polishes message wording; a safety gate checks every LLM message.

## Using the dashboard

1. **Panel** – all patients sorted Red → Amber → Green, with the top alert. Download the weekly report.
2. **Patient detail** – BP and sugar charts with targets, weekly summary, alerts, the drafted WhatsApp message (edit → *Approve & send*), the doctor escalation, the reminder schedule, and the agent trace.
3. **New reading** – type a WhatsApp-style message like `BP 185/120 pulse 90 chest pain` and watch the status change.
4. **Outbox** – everything sent.

## Data format

`data/patients.csv`
```
patient_id,name,age,sex,phone,language,conditions,sbp_target_max,dbp_target_max,fbg_target_min,fbg_target_max,pulse_min,pulse_max,checkin_frequency,asha_name,asha_phone
P002,Ramesh Naidu,66,M,+919000000001,te,hypertension;diabetes,140,90,80,130,60,100,daily,Sujatha,+919100000001
```
`data/vitals.csv`
```
patient_id,date,systolic,diastolic,pulse,fasting_glucose,symptoms
P002,2026-12-05,157,95,78,120,
```
Empty cells are fine (e.g. no sugar for a BP-only patient). Make new sample data with `python scripts/make_sample_data.py`.

## API

```bash
curl http://127.0.0.1:8000/demo                       # run on sample data
curl -X POST http://127.0.0.1:8000/analyze -H "Content-Type: application/json" \
     -d '{"patients":[...], "vitals":[...]}'
```
`POST /webhook/whatsapp` – point the Twilio sandbox "When a message comes in" URL here; the patient's reply is parsed, saved, and a RED reading gets an instant safety reply.

## Deploy the live demo (Streamlit Community Cloud)

1. Push this folder to a **public GitHub repo**.
2. Go to share.streamlit.io → *New app* → pick the repo, branch `main`, file `app.py` → *Deploy*.
3. (Optional) add Twilio / OpenAI keys under *Settings → Secrets*.

Hugging Face Spaces also works: create a Space with the **Streamlit** SDK and upload these files.

## Project layout

```
agent/
  config.py      thresholds (one place, easy for a doctor to review)
  ingest.py      load + validate data, parse WhatsApp text
  trends.py      7-day stats, slopes, streaks
  risk.py        Green/Amber/Red rules
  adherence.py   missed check-ins + reminder schedule
  messages.py    WhatsApp templates (en/te), doctor SBAR, LLM safety gate
  notify.py      Twilio sandbox or dry-run outbox
  graph.py       the agent state machine
app.py           Streamlit dashboard
api.py           FastAPI + Twilio webhook
data/            synthetic sample panel (10 patients, 4 weeks)
tests/           pytest suite
NOTES.md         how it works, how it was tested, fail-safe case
```

See **[NOTES.md](NOTES.md)** for the design, testing, and the fail-safe example.

> ⚠️ Demo only. All patients are synthetic. Thresholds must be approved by a doctor before clinical use. The agent never changes medicines; it only flags and messages.
