# Demo video script (about 2.5 minutes)

Record the screen with the Streamlit app open. Speak slowly.

**0:00 – 0:15 · Problem**
"Primary health centres see hypertension and diabetes patients only once a month. In between, BP or sugar can drift and nobody notices until an emergency. This agent watches patients every day and tells the ASHA and the doctor who needs help."

**0:15 – 0:40 · Panel tab**
"Here are 10 patients for the week ending 5 December. The agent sorted them: 3 Red, 4 Amber, 3 Green. Each row shows the main reason."
Point to P003 (BP 186/122), P004 (sugar 52), P008 (chest pain).

**0:40 – 1:15 · Patient detail – P002 Ramesh (Amber)**
"Ramesh's BP is not an emergency yet, but it has gone up every day this week and is above his own target. The agent finds this multi-day trend."
Show chart, weekly summary, alerts. "He speaks Telugu, so the check-in message is in Telugu. The nurse can edit it and press Approve & send."
Click **Approve & send**.

**1:15 – 1:40 · Patient detail – P003 Savitri (Red)**
"Savitri's BP is 186/122 and she has kidney disease. The agent marks her Red and has already sent this short SBAR note to the duty doctor. Her message tells her to rest, not to change her medicines, and to call 108 if symptoms appear."

**1:40 – 2:00 · Extra credit – P006 Suresh**
"Suresh stopped sending readings 5 days ago and usually skips Sundays. The agent planned reminders: a friendly message, a second one in the evening, and a home-visit task for his ASHA."

**2:00 – 2:20 · Fail-safe – P007 Padma**
"Padma typed 31/80 instead of 131/80. The agent does not raise a false emergency, and it also does not call her Green. It asks her to measure again."

**2:20 – 2:40 · Live input – New reading tab**
Pick P001 Lakshmi (Green). Type `BP 150/95 pulse 82 sugar 160 feeling breathless` → Add.
"A breathless symptom makes her Red at once, even before the numbers are very high, and the doctor is alerted."
Open Outbox to show the sent messages.

**2:40 – 2:50 · Close**
"Rules make every decision explainable; the LLM is only optional for wording and goes through a safety check. 26 tests cover the rules and the fail-safe cases. Thank you."
