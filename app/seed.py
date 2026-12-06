"""Load synthetic demo data: python -m app.seed"""
from datetime import timedelta

from . import repository
from .database import connect, init_db

PATIENT = "demo-patient-001"
# (days ago, symptom, severity)
DATA = [(28, "headache", 4), (24, "fatigue", 5), (20, "headache", 6), (15, "nausea", 3),
        (11, "headache", 7), (7, "fatigue", 5), (3, "headache", 8), (1, "dizziness", 4)]

if __name__ == "__main__":
    init_db()
    conn = connect()
    if repository.list_symptoms(conn, PATIENT):
        print(f"{PATIENT} already has logs; nothing added.")
    else:
        now = repository.utc_now()
        for ago, symptom, sev in DATA:
            repository.add_symptom(conn, PATIENT, symptom, sev,
                                   repository.to_ts(now - timedelta(days=ago, hours=ago % 5)))
        print(f"Added {len(DATA)} synthetic logs for {PATIENT}.")
    conn.close()
