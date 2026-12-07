"""Sending messages.

If Twilio keys are set, messages go out through the Twilio WhatsApp
sandbox. If not, they are written to outbox/outbox.jsonl (dry run), so
the demo works with no account.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

OUTBOX = Path(os.getenv("OUTBOX_PATH", Path(__file__).resolve().parent.parent / "outbox" / "outbox.jsonl"))


def twilio_ready() -> bool:
    return all(os.getenv(k) for k in ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM"])


def send_whatsapp(to: str, body: str, meta: dict | None = None, force_dry_run: bool = False) -> dict:
    rec = {"time": datetime.now().isoformat(timespec="seconds"), "to": to, "body": body,
           "meta": meta or {}, "channel": "dry_run", "status": "queued"}
    if twilio_ready() and not force_dry_run and to:
        try:
            from twilio.rest import Client
            client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
            dest = to if to.startswith("whatsapp:") else f"whatsapp:{to}"
            msg = client.messages.create(from_=os.environ["TWILIO_WHATSAPP_FROM"], to=dest, body=body)
            rec.update(channel="twilio", status=msg.status, sid=msg.sid)
        except Exception as e:  # never crash the agent because sending failed
            rec.update(channel="twilio", status="failed", error=str(e)[:200])
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    with OUTBOX.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_outbox(limit: int = 50) -> list[dict]:
    if not OUTBOX.exists():
        return []
    lines = OUTBOX.read_text(encoding="utf-8").strip().splitlines()
    return [json.loads(x) for x in lines[-limit:]][::-1]
