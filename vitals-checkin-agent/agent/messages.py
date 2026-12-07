"""Step 4: draft WhatsApp messages.

Safe by default: messages come from fixed templates checked by a doctor.
An LLM can be switched on to make the wording warmer, but its output is
checked by `is_safe_message`. If the check fails, the template is used.
The agent NEVER tells a patient to change a medicine dose.
"""
from __future__ import annotations

import os
import re

from .config import EMERGENCY_NUMBER

CLINIC = os.getenv("CLINIC_NAME", "PHC Care Team")

ISSUE_WORDS = {
    "en": {"BP": "BP", "SUGAR": "sugar", "PULSE": "pulse", "HYPO": "low sugar",
           "HYPER": "high sugar", "LOWBP": "low BP"},
    "te": {"BP": "BP", "SUGAR": "షుగర్", "PULSE": "పల్స్", "HYPO": "షుగర్ తక్కువ",
           "HYPER": "షుగర్ ఎక్కువ", "LOWBP": "BP తక్కువ"},
}

T = {
    "en": {
        "GREEN": ("Namaste {name} 🙏\nYour readings this week look good. "
                  "Average BP {bp}{sugar_part}.\nPlease keep taking your medicines on time "
                  "and keep sending your readings. Well done! – {clinic}"),
        "AMBER": ("Namaste {name} 🙏\nThank you for sending your readings. This week your {issues} "
                  "was higher/lower than your target.\nPlease:\n• take your medicines on time\n"
                  "• eat less salt and sugar, walk a little every day\n"
                  "• check again tomorrow morning and send the reading\n"
                  "{asha} will call you soon. If you get chest pain, breathlessness or a "
                  "very bad headache, call {emergency} at once. – {clinic}"),
        "RED": ("Namaste {name} 🙏\nYour latest reading needs attention today. "
                "We have told the duty doctor and they will call you soon.\n"
                "Please sit and rest. Do not stop or change your medicines on your own.\n"
                "{hypo_line}"
                "If you have chest pain, breathlessness, fainting, weakness on one side "
                "or confusion, call {emergency} now or go to the nearest hospital. – {clinic}"),
        "HYPO_LINE": "If you feel shaky, sweaty or dizzy, drink sugar or glucose in water right now.\n",
        "RECHECK": ("Namaste {name} 🙏\nOne reading you sent looks unusual ({detail}). "
                    "Please sit quietly for 5 minutes, check again and send the new reading. "
                    "Thank you! – {clinic}"),
        "MISSED": ("Namaste {name} 🙏\nWe did not get your BP/sugar reading yet. "
                   "Please check when you can and send it here.\n"
                   "Example: BP 130/80 pulse 76 sugar 110 – {clinic}"),
        "MISSED_2": ("Namaste {name}, a gentle reminder 🙏 Your reading is still pending. "
                     "It takes just 2 minutes and helps the doctor keep you safe. – {clinic}"),
        "NUDGE": ("Good morning {name} 🙏 Just a reminder to check and send today's reading. – {clinic}"),
        "ENCOURAGE": ("Namaste {name} 🙏 Sending your reading regularly helps us catch problems early. "
                      "Can you try to send it every {freq_word}? – {clinic}"),
    },
    "te": {
        "GREEN": ("నమస్తే {name} గారు 🙏\nఈ వారం మీ రీడింగ్స్ బాగున్నాయి. సగటు BP {bp}{sugar_part}.\n"
                  "మందులు సమయానికి వేసుకోండి, రీడింగ్స్ పంపుతూ ఉండండి. చాలా బాగుంది! – {clinic}"),
        "AMBER": ("నమస్తే {name} గారు 🙏\nరీడింగ్స్ పంపినందుకు ధన్యవాదాలు. ఈ వారం మీ {issues} "
                  "మీ లక్ష్యం కంటే మారింది.\nదయచేసి:\n• మందులు సమయానికి వేసుకోండి\n"
                  "• ఉప్పు, చక్కెర తగ్గించండి, రోజూ కొంచెం నడవండి\n"
                  "• రేపు ఉదయం మళ్ళీ చెక్ చేసి పంపండి\n"
                  "{asha} త్వరలో మీకు ఫోన్ చేస్తారు. ఛాతీ నొప్పి, ఊపిరి ఆడకపోవడం లేదా "
                  "తీవ్రమైన తలనొప్పి ఉంటే వెంటనే {emergency} కి కాల్ చేయండి. – {clinic}"),
        "RED": ("నమస్తే {name} గారు 🙏\nమీ తాజా రీడింగ్ కి ఈరోజే జాగ్రత్త అవసరం. "
                "డ్యూటీ డాక్టర్ గారికి తెలియజేశాము, వారు త్వరలో ఫోన్ చేస్తారు.\n"
                "కూర్చుని విశ్రాంతి తీసుకోండి. మీ మందులు మీరే ఆపవద్దు, మార్చవద్దు.\n"
                "{hypo_line}"
                "ఛాతీ నొప్పి, ఊపిరి ఆడకపోవడం, స్పృహ తప్పడం, ఒక వైపు బలహీనత లేదా అయోమయం ఉంటే "
                "వెంటనే {emergency} కి కాల్ చేయండి లేదా దగ్గరి ఆసుపత్రికి వెళ్ళండి. – {clinic}"),
        "HYPO_LINE": "వణుకు, చెమట లేదా తల తిరగడం ఉంటే వెంటనే నీటిలో చక్కెర/గ్లూకోజ్ కలిపి తాగండి.\n",
        "RECHECK": ("నమస్తే {name} గారు 🙏\nమీరు పంపిన ఒక రీడింగ్ సరిగా లేనట్లు ఉంది ({detail}). "
                    "దయచేసి 5 నిమిషాలు ప్రశాంతంగా కూర్చుని మళ్ళీ చెక్ చేసి పంపండి. ధన్యవాదాలు! – {clinic}"),
        "MISSED": ("నమస్తే {name} గారు 🙏\nమీ BP/షుగర్ రీడింగ్ ఇంకా రాలేదు. వీలైనప్పుడు చెక్ చేసి "
                   "ఇక్కడ పంపండి.\nఉదాహరణ: BP 130/80 pulse 76 sugar 110 – {clinic}"),
        "MISSED_2": ("నమస్తే {name} గారు 🙏 మీ రీడింగ్ ఇంకా రావాలి. 2 నిమిషాలు చాలు, "
                     "డాక్టర్ మిమ్మల్ని జాగ్రత్తగా చూసుకోవడానికి ఇది సహాయపడుతుంది. – {clinic}"),
        "NUDGE": "శుభోదయం {name} గారు 🙏 ఈరోజు రీడింగ్ చెక్ చేసి పంపడం మర్చిపోకండి. – {clinic}",
        "ENCOURAGE": ("నమస్తే {name} గారు 🙏 రీడింగ్స్ క్రమం తప్పకుండా పంపితే సమస్యలు ముందే "
                      "తెలుస్తాయి. ప్రతి {freq_word} పంపడానికి ప్రయత్నించండి. – {clinic}"),
    },
}
FREQ_WORD = {"en": {"daily": "day", "weekly": "week"}, "te": {"daily": "రోజు", "weekly": "వారం"}}


def _lang(patient) -> str:
    lang = str(patient.get("language", "en")).lower()[:2]
    return lang if lang in T else "en"


def _first_name(patient) -> str:
    return str(patient.get("name", "")).split(" ")[0] or "there"


def _issue_keys(risk) -> list[str]:
    keys = []
    for a in risk.alerts:
        c = a.code
        k = ("HYPO" if c.startswith("HYPO") else "HYPER" if c.startswith("HYPER")
             else "LOWBP" if c in ("BP_LOW", "ELDERLY_LOW_BP")
             else "BP" if c.startswith("BP") else "SUGAR" if c.startswith("SUGAR")
             else "PULSE" if c.startswith("PULSE") else None)
        if k and k not in keys:
            keys.append(k)
    return keys


def draft_patient_message(patient, risk, trends, adherence) -> dict:
    """Return {'kind', 'text'} for the weekly check-in."""
    lang = _lang(patient)
    t = T[lang]
    base = dict(name=_first_name(patient), clinic=CLINIC, emergency=EMERGENCY_NUMBER,
                asha=patient.get("asha_name") or ("Your health worker" if lang == "en" else "మీ ఆశా వర్కర్"))

    if risk.status == "RED":
        hypo = any(a.code.startswith("HYPO") for a in risk.alerts)
        return {"kind": "red_checkin", "text": t["RED"].format(hypo_line=t["HYPO_LINE"] if hypo else "", **base)}

    if risk.status == "AMBER":
        issue_keys = _issue_keys(risk)
        if not issue_keys:
            # Amber only because of data problems -> ask for a reading, not a lecture.
            if risk.needs_recheck:
                detail = next(a for a in risk.alerts if a.code == "DATA_ERROR").detail
                return {"kind": "recheck", "text": t["RECHECK"].format(detail=detail, **base)}
            return {"kind": "missed_reminder", "text": t["MISSED"].format(**base)}
        words = [ISSUE_WORDS[lang][k] for k in issue_keys]
        msg = t["AMBER"].format(issues=", ".join(words), **base)
        if risk.needs_recheck:
            detail = next(a for a in risk.alerts if a.code == "DATA_ERROR").detail
            msg += "\n\n" + t["RECHECK"].format(detail=detail, **base)
        return {"kind": "amber_checkin", "text": msg}

    s, d, g = trends["systolic"], trends["diastolic"], trends["fasting_glucose"]
    bp = f"{s['mean']:.0f}/{d['mean']:.0f}" if s.get("count") else "-"
    sugar_part = ""
    if g.get("count"):
        sugar_part = f", sugar {g['mean']:.0f} mg/dL" if lang == "en" else f", షుగర్ {g['mean']:.0f} mg/dL"
    return {"kind": "green_checkin", "text": t["GREEN"].format(bp=bp, sugar_part=sugar_part, **base)}


def draft_reminder(patient, job: dict) -> str:
    lang = _lang(patient)
    t = T[lang]
    base = dict(name=_first_name(patient), clinic=CLINIC)
    if job["kind"] == "missed_reminder":
        return (t["MISSED"] if job["level"] == 1 else t["MISSED_2"]).format(**base)
    if job["kind"] == "pattern_nudge":
        return t["NUDGE"].format(**base)
    if job["kind"] == "encourage":
        return t["ENCOURAGE"].format(freq_word=FREQ_WORD[lang][patient["checkin_frequency"]], **base)
    # Messages to the ASHA are always English + plain.
    if job["kind"] == "asha_followup":
        return (f"ASHA task: please phone {patient.get('name')} ({patient.get('phone')}). "
                f"{job['why'].split(',')[0].capitalize()}. Ask them to send BP/sugar today.")
    if job["kind"] == "asha_home_visit":
        return (f"ASHA task: HOME VISIT for {patient.get('name')} ({patient.get('phone')}). "
                f"{job['why']}. Measure BP/pulse/sugar and log it in the app.")
    return ""


def draft_doctor_escalation(patient, risk, trends, adherence) -> str:
    """Short SBAR note for the duty doctor."""
    s, d, p, g = (trends[k] for k in ["systolic", "diastolic", "pulse", "fasting_glucose"])
    reds = [a for a in risk.alerts if a.level == "RED"]
    ambers = [a for a in risk.alerts if a.level == "AMBER"]
    lines = [
        f"🔴 URGENT – {patient.get('name')} ({patient['patient_id']}), {patient.get('age', '?'):.0f}y "
        f"{patient.get('sex', '')}",
        f"Phone: {patient.get('phone')} | ASHA: {patient.get('asha_name')} {patient.get('asha_phone', '')}",
        "S: " + "; ".join(a.text for a in reds),
        "B: Conditions: " + (", ".join(patient["conditions_list"]) or "none recorded")
        + f". Targets BP <= {patient['sbp_target_max']:.0f}/{patient['dbp_target_max']:.0f}"
        + (f", FBG {patient['fbg_target_min']:.0f}-{patient['fbg_target_max']:.0f}" if g.get("count") else ""),
        "A: 7-day "
        + (f"BP mean {s['mean']:.0f}/{d['mean']:.0f} (max {s['max']:.0f}/{d['max']:.0f})" if s.get("count") else "BP n/a")
        + (f", pulse mean {p['mean']:.0f}" if p.get("count") else "")
        + (f", FBG mean {g['mean']:.0f} (range {g['min']:.0f}-{g['max']:.0f})" if g.get("count") else "")
        + f". Adherence {adherence['adherence_pct']}%.",
    ]
    if ambers:
        lines.append("Also: " + "; ".join(a.text for a in ambers[:3]))
    lines.append("R: Please call the patient today. Patient has been told to rest and call 108 if symptoms worsen.")
    return "\n".join(lines)


# ---------------- optional LLM polish with a safety gate ----------------
_UNSAFE = [
    r"\b\d+\s*(mg|mcg|units?|iu|ml|tablets?|tabs?)\b",   # any dose
    r"\b(increase|decrease|double|reduce|skip|stop)\b.{0,30}\b(dose|medicine|medication|insulin|tablet)",
    r"\bno need (to|for) (see|visit|call)",
    r"\b(you are|you're) (fine|okay|ok)\b",
    r"\bdiagnos",
]


def is_safe_message(text: str, status: str) -> tuple[bool, str]:
    low = text.lower()
    # "Do not stop your medicines" is a SAFE sentence. Remove it before checking.
    low = re.sub(r"\b(do not|don't|never)\s+(stop|change|skip)[^.\n]{0,40}", "", low)
    for pat in _UNSAFE:
        if re.search(pat, low):
            return False, f"blocked pattern: {pat}"
    if len(text) > 900:
        return False, "too long for WhatsApp"
    if status in ("RED", "AMBER") and EMERGENCY_NUMBER not in text:
        return False, "missing emergency number"
    return True, "ok"


def polish_with_llm(text: str, status: str) -> tuple[str, str]:
    """Try to make the text warmer with an LLM. Returns (text, note)."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return text, "template (no LLM key set)"
    try:
        from openai import OpenAI
        client = OpenAI(api_key=key, base_url=os.getenv("OPENAI_BASE_URL") or None)
        out = client.chat.completions.create(
            model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            temperature=0.3,
            messages=[
                {"role": "system", "content": (
                    "Rewrite this WhatsApp health message to sound warm and simple for a rural Indian "
                    "patient. Keep the same language, same meaning, every safety instruction and the "
                    "emergency number. Never mention medicine names or doses. Max 600 characters.")},
                {"role": "user", "content": text}],
        ).choices[0].message.content.strip()
        ok, why = is_safe_message(out, status)
        if ok:
            return out, "LLM polished, passed safety check"
        return text, f"LLM output rejected ({why}) - template used"
    except Exception as e:  # network down, bad key, etc.
        return text, f"LLM error ({type(e).__name__}) - template used"
