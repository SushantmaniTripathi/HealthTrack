"""Unit tests for the persistence layer, independent of HTTP."""
from datetime import timedelta

import pytest

from app import repository
from app.database import connect, init_db

P = "patient-1"


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("HEALTHTRACK_DB", str(tmp_path / "repository.db"))
    init_db()
    connection = connect()
    yield connection
    connection.close()


def ts(conn, days_ago, hour=0):
    return repository.to_ts(repository.utc_now() - timedelta(days=days_ago, hours=hour))


def test_timestamps_are_utc_iso_strings():
    now = repository.utc_now()
    assert now.tzinfo is not None
    assert repository.to_ts(now).endswith("Z")
    assert len(repository.to_ts(now)) == len("2026-01-01T00:00:00.000000Z")


def test_add_and_read_back(conn):
    saved = repository.add_symptom(conn, P, "headache", 6)
    assert saved["id"] == 1
    assert saved["patient_id"] == P
    assert saved["severity"] == 6
    assert saved["timestamp"].endswith("Z")
    assert repository.list_symptoms(conn, P) == [saved]


def test_list_is_ordered_and_filtered(conn):
    repository.add_symptom(conn, "other", "nausea", 2, ts(conn, 5))
    repository.add_symptom(conn, P, "later", 4, ts(conn, 1))
    repository.add_symptom(conn, P, "earlier", 8, ts(conn, 3))

    logs = repository.list_symptoms(conn, P)
    assert [log["symptom_description"] for log in logs] == ["earlier", "later"]


def test_equal_timestamps_use_insertion_order(conn):
    stamp = ts(conn, 1)
    for description in ("a", "b", "c"):
        repository.add_symptom(conn, P, description, 3, stamp)
    assert [log["symptom_description"] for log in repository.list_symptoms(conn, P)] == [
        "a", "b", "c"
    ]


def test_daily_trends_average_and_window(conn):
    repository.add_symptom(conn, P, "a", 2, ts(conn, 2))
    repository.add_symptom(conn, P, "b", 6, ts(conn, 2))
    repository.add_symptom(conn, P, "c", 9, ts(conn, 1))
    repository.add_symptom(conn, P, "old", 10, ts(conn, 45))

    trends = repository.daily_trends(conn, P, days=30)
    assert [point["average_severity"] for point in trends["points"]] == [4.0, 9.0]
    assert [point["count"] for point in trends["points"]] == [2, 1]
    assert trends["start_date"] < trends["end_date"]


def test_daily_trends_for_unknown_patient(conn):
    trends = repository.daily_trends(conn, "nobody", days=30)
    assert trends["points"] == []
    assert trends["patient_id"] == "nobody"


def test_summary_for_empty_patient(conn):
    summary = repository.summary(conn, "nobody")
    assert summary == {
        "patient_id": "nobody",
        "total_logs": 0,
        "average_severity": None,
        "max_severity": None,
        "top_symptoms": [],
        "first_logged": None,
        "last_logged": None,
    }


def test_summary_counts_symptoms_case_insensitively(conn):
    for description, severity in [("Headache", 4), ("headache", 8), ("fatigue", 3)]:
        repository.add_symptom(conn, P, description, severity)

    summary = repository.summary(conn, P)
    assert summary["total_logs"] == 3
    assert summary["average_severity"] == 5.0
    assert summary["max_severity"] == 8
    assert summary["top_symptoms"][0] == {"symptom": "headache", "count": 2}
    assert summary["first_logged"] <= summary["last_logged"]
