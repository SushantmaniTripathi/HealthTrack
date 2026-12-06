"""All SQL lives here: writes, ordered reads, trend and summary queries."""
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

TS_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(TS_FORMAT)


def add_symptom(
    conn: sqlite3.Connection,
    patient_id: str,
    description: str,
    severity: int,
    timestamp: str | None = None,
) -> dict[str, Any]:
    ts = timestamp or to_ts(utc_now())
    cur = conn.execute(
        "INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp) "
        "VALUES (?, ?, ?, ?)",
        (patient_id, description, severity, ts),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM symptom_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def list_symptoms(conn: sqlite3.Connection, patient_id: str) -> list[dict[str, Any]]:
    # Oldest first; id breaks ties so equal timestamps stay stable.
    rows = conn.execute(
        "SELECT * FROM symptom_logs WHERE patient_id = ? ORDER BY timestamp ASC, id ASC",
        (patient_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def daily_trends(
    conn: sqlite3.Connection, patient_id: str, days: int = 30, now: datetime | None = None
) -> dict[str, Any]:
    """Average severity per UTC calendar day, ascending. Days without logs are omitted."""
    now = now or utc_now()
    start_day = (now - timedelta(days=days - 1)).date()
    start_ts = f"{start_day.isoformat()}T00:00:00.000000Z"
    end_ts = to_ts(now)
    rows = conn.execute(
        "SELECT substr(timestamp, 1, 10) AS day, AVG(severity) AS avg_sev, COUNT(*) AS n "
        "FROM symptom_logs WHERE patient_id = ? AND timestamp >= ? AND timestamp <= ? "
        "GROUP BY day ORDER BY day ASC",
        (patient_id, start_ts, end_ts),
    ).fetchall()
    return {
        "patient_id": patient_id,
        "days": days,
        "start_date": start_day.isoformat(),
        "end_date": now.date().isoformat(),
        "points": [
            {"date": r["day"], "average_severity": round(r["avg_sev"], 2), "count": r["n"]}
            for r in rows
        ],
    }


def summary(conn: sqlite3.Connection, patient_id: str) -> dict[str, Any]:
    logs = list_symptoms(conn, patient_id)
    if not logs:
        return {
            "patient_id": patient_id,
            "total_logs": 0,
            "average_severity": None,
            "max_severity": None,
            "top_symptoms": [],
            "first_logged": None,
            "last_logged": None,
        }
    counts = Counter(log["symptom_description"].lower() for log in logs)
    sev = [log["severity"] for log in logs]
    return {
        "patient_id": patient_id,
        "total_logs": len(logs),
        "average_severity": round(sum(sev) / len(sev), 2),
        "max_severity": max(sev),
        "top_symptoms": [{"symptom": s, "count": c} for s, c in counts.most_common(3)],
        "first_logged": logs[0]["timestamp"],
        "last_logged": logs[-1]["timestamp"],
    }
