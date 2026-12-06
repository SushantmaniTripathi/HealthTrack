"""SQLite connection and schema setup."""
import sqlite3

from .config import db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS symptom_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL CHECK (length(patient_id) > 0),
    symptom_description TEXT NOT NULL CHECK (length(symptom_description) > 0),
    severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 10),
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_patient_time ON symptom_logs (patient_id, timestamp);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
