## How it works

The agent is a small **state machine in plain Python**. For each patient it runs these steps:

| Step | What it does |
|---|---|
| **1. Ingest** | Loads patient profiles (age, conditions, personal targets) and vitals logs (CSV, JSON API, or a WhatsApp text like `BP 150/95 pulse 82 sugar 160`). |
| **2. Validate** | Checks every reading. Impossible values (e.g. BP `31/80`, sugar `1100`) are **kept but not trusted**. |
| **3. Trends** | For the last 7 days: average, min/max, slope per day, readings out of the patient's own target, and streaks. |
| **4. Adherence** | Last 28 days: % of check-ins sent, days since last log, missed check-ins, and weekdays the patient usually forgets. |
| **5. Classify** | Rule engine gives **GREEN / AMBER / RED** with a reason for every alert. |
| **6. Draft** | WhatsApp message in the patient's language (English / Telugu). RED also gets a short SBAR note for the duty doctor. |
| **7. Route** | RED → duty doctor gets the alert at once. Patient messages wait for the ASHA/nurse to **approve** in the app. |
| **8. Summary** | Weekly trend summary per patient + a panel report. |

### Risk rules (from ACC/AHA 2017 BP guideline, ADA glucose levels, India NP-NCD protocol)

- **RED** (call doctor now): BP ≥ 180/120 · systolic < 90 · fasting sugar < 54 or ≥ 300 · pulse < 45 or > 130 · BP ≥ 160/100 on 3 readings in a row (≥ 150/95 if CKD / heart disease / past stroke) · any red-flag symptom (chest pain, breathless, one-side weakness, confusion…).
- **AMBER** (call / recheck): out of personal target on 2 readings in a row or 3+ times in the week · BP or sugar rising every day · sugar 54–69 or 250–299 · low BP in age 75+ · a crisis reading earlier in the week · **bad data, missed logs, or too few readings**.
- **GREEN**: none of the above **and** enough good readings.

All numbers live in `agent/config.py`. A doctor must review them before real use.

### Why rules and not an LLM for the decision?
Risk status must be **explainable and repeatable**. The same data always gives the same answer, and every alert says why. An LLM is used only (optionally) to make message wording warmer, and its output must pass a **safety gate**: no medicine doses, no "stop/increase your medicine", no "you are fine, no need to see a doctor", and the emergency number 108 must stay in AMBER/RED messages. If the gate fails, the doctor-approved template is used.

### Missed check-ins (extra credit)
- 1 missed → friendly reminder next morning.
- 2 missed → second reminder that evening + ASHA asked to phone the patient.
- 3+ missed → ASHA home-visit task.
- Patient often misses the same weekday (e.g. Sundays) → a nudge that morning, before they forget.
- Adherence below 60% → weekly encouragement message.

## How I tested it

- **Synthetic panel of 10 patients × 4 weeks** (`scripts/make_sample_data.py`). Each patient tests one behaviour: stable, BP creeping up, BP crisis, low sugar, sugar rising, stopped logging, typo, chest pain with normal BP, weekly logger, always skips Sundays.
- **26 automated tests** (`pytest -q`): every sample patient gets the expected colour, plus single-rule tests (crisis, old crisis reading, hypo levels, sustained BP with lower bar for CKD, symptom override), fail-safe tests, reminder escalation, weekly vs daily patients, Telugu messages, the LLM safety gate, and the WhatsApp text parser.
- **Manual end-to-end** in the Streamlit app: add a WhatsApp reading → status changes → message drafted → approve & send → shows in Outbox.

## One case where it fails safely

**Patient P007 (Padma Reddy)** types her BP as **`31/80`** instead of `131/80`.

- A naive system would read systolic 31 as **dangerously low BP → RED → false emergency**, or it would just average it in and hide the problem.
- Our agent sees that 31 is outside the possible range (60–260) and lower than the diastolic. It **does not use the reading**, but it also **does not mark her GREEN**. She becomes **AMBER – "needs recheck"**, and the message asks her to sit for 5 minutes, measure again and send the new reading.

The same rule protects against missing data: a patient who sends too few readings, or stops sending, can **never** be shown as GREEN, because "no news" is not "good news".

### Known limits
- Rules are a demo starting point, not a validated clinical tool.
- Symptom detection is keyword-based (English only); it may miss unusual wording, so the agent leans towards escalation.
- Twilio sandbox only sends to numbers that joined the sandbox.
