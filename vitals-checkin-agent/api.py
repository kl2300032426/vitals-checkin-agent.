"""Small FastAPI service around the agent.

Run:  uvicorn api:app --reload
Docs: http://127.0.0.1:8000/docs
"""
from datetime import date
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, Form
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from agent import run_agent, to_json
from agent.ingest import load_patients, parse_whatsapp_reading

DATA = Path(__file__).parent / "data"
app = FastAPI(title="Vitals Check-in Agent")


class AnalyzeRequest(BaseModel):
    patients: list[dict]
    vitals: list[dict]
    as_of: date | None = None
    use_llm: bool = False


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    """Send patients + vitals as JSON, get statuses, alerts, messages and reminders back."""
    run = run_agent(req.patients, req.vitals, as_of=req.as_of, use_llm=req.use_llm, dry_run=True)
    return to_json(run)


@app.get("/demo")
def demo():
    """Run the agent on the bundled sample panel."""
    return to_json(run_agent(DATA / "patients.csv", DATA / "vitals.csv", dry_run=True))


@app.post("/webhook/whatsapp", response_class=PlainTextResponse)
def whatsapp_webhook(From: str = Form(...), Body: str = Form(...)):
    """Twilio calls this when a patient replies, e.g. 'BP 150/95 pulse 82 sugar 160'.
    The reading is saved and the patient gets an instant safety reply if it is RED."""
    phone = From.replace("whatsapp:", "")
    patients = load_patients(DATA / "patients.csv")
    match = patients[patients["phone"] == phone]
    if match.empty:
        return "Sorry, this number is not registered. Please contact your ASHA worker."
    pid = match.iloc[0]["patient_id"]
    row = {"patient_id": pid, "date": date.today().isoformat(), **parse_whatsapp_reading(Body)}
    vitals = pd.concat([pd.read_csv(DATA / "vitals.csv"), pd.DataFrame([row])], ignore_index=True)
    vitals.to_csv(DATA / "vitals.csv", index=False)
    run = run_agent(match, vitals, as_of=date.today(), dry_run=True)
    s = run["results"][0]
    if s["risk"].status == "RED":
        return s["patient_message"]["text"]
    return "Thank you 🙏 Your reading is saved. Your health team will review it."
