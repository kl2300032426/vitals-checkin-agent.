"""All clinical thresholds in one place.

These numbers come from widely used guidelines (ACC/AHA 2017 hypertension
guideline, ADA Standards of Care for glucose, India NP-NCD screening
protocol). They are a STARTING POINT for a demo. A doctor at the PHC must
review and sign off on them before real use.
"""

# How many days of data one "weekly review" looks at.
WINDOW_DAYS = 7

# A reading outside these limits is almost surely a typing or device error.
# The agent never trusts it. It asks for a recheck instead.
PLAUSIBLE = {
    "systolic": (60, 260),
    "diastolic": (30, 160),
    "pulse": (30, 200),
    "fasting_glucose": (20, 600),
}

# RED = call the duty doctor now.
RED = {
    "sbp_crisis": 180,        # systolic >= 180  -> hypertensive crisis range
    "dbp_crisis": 120,        # diastolic >= 120
    "sbp_low": 90,            # systolic < 90    -> low BP / shock risk
    "fbg_low_severe": 54,     # glucose < 54     -> level 2 hypoglycaemia
    "fbg_high_severe": 300,   # glucose >= 300   -> risk of DKA / HHS
    "pulse_low": 45,
    "pulse_high": 130,
}

# AMBER = needs a nurse / ASHA call and closer watch.
AMBER = {
    "fbg_low": 70,            # glucose 54-69    -> level 1 hypoglycaemia
    "fbg_high": 250,
    "sustained_sbp": 160,     # stage-2 BP that stays high
    "sustained_dbp": 100,
    "sustained_n": 3,         # ... on this many readings in a row
    "above_target_n": 3,      # readings above personal target in the window
    "streak_n": 2,            # readings in a row above personal target
    "sbp_slope_per_day": 2.0,     # mmHg per day rise over the window
    "fbg_slope_per_day": 5.0,     # mg/dL per day rise over the window
    "elderly_age": 75,
    "elderly_sbp_low": 100,   # very low BP in elderly -> fall risk
}

# Patients with these conditions get a lower bar for "sustained high BP = RED".
HIGH_RISK_CONDITIONS = {"ckd", "heart_disease", "stroke_history"}
HIGH_RISK_SUSTAINED = {"sbp": 150, "dbp": 95}

# Words in a patient's symptom note that mean "send to doctor now",
# no matter what the numbers say.
RED_FLAG_SYMPTOMS = [
    "chest pain", "chest tightness", "breathless", "shortness of breath",
    "can't breathe", "cannot breathe", "faint", "fainted", "unconscious",
    "confusion", "confused", "slurred", "weakness one side", "one side weak",
    "face drooping", "severe headache", "blurred vision", "vision loss",
    "seizure", "fits", "vomiting", "very sleepy", "drowsy", "sweating a lot",
]

# Expected gap between check-ins (days) for each plan.
CHECKIN_INTERVAL = {"daily": 1, "weekly": 7}

# Minimum readings in the window before the agent will call someone "Green".
MIN_READINGS_FOR_GREEN = {"daily": 4, "weekly": 1}

# National ambulance number in India.
EMERGENCY_NUMBER = "108"
