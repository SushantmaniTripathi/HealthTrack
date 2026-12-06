from datetime import timedelta

import pytest

from app import repository
from app.database import connect

P = "patient-1"


def post(client, desc="headache", sev=5, pid=P):
    return client.post("/api/symptoms",
                       json={"patient_id": pid, "symptom_description": desc, "severity": sev})


def test_valid_entry_is_stored_with_all_fields(client):
    r = post(client)
    assert r.status_code == 201
    saved = r.json()["symptom"]
    assert r.json()["message"]
    assert (saved["patient_id"], saved["symptom_description"], saved["severity"]) == (P, "headache", 5)
    assert saved["timestamp"].endswith("Z")


def test_five_entries_have_unique_timestamps_and_read_back(client):
    for i in range(5):
        assert post(client, f"symptom {i}", i + 1).status_code == 201
    logs = client.get(f"/api/patients/{P}/symptoms").json()
    assert len(logs) == 5
    assert len({l["timestamp"] for l in logs}) == 5


def test_history_is_ascending_and_filtered_by_patient(client):
    post(client, "first")
    post(client, "other patient", pid="someone-else")
    post(client, "second")
    logs = client.get(f"/api/patients/{P}/symptoms").json()
    assert [l["symptom_description"] for l in logs] == ["first", "second"]
    assert logs[0]["timestamp"] <= logs[1]["timestamp"]


def test_equal_timestamps_fall_back_to_id_order(client):
    conn = connect()
    for desc in ("a", "b", "c"):
        repository.add_symptom(conn, P, desc, 3, "2026-01-01T00:00:00.000000Z")
    conn.close()
    logs = client.get(f"/api/patients/{P}/symptoms").json()
    assert [l["symptom_description"] for l in logs] == ["a", "b", "c"]


@pytest.mark.parametrize("sev", [1, 10])
def test_severity_boundaries_accepted(client, sev):
    assert post(client, sev=sev).status_code == 201


@pytest.mark.parametrize("sev", [0, 11, -1, 5.5, "5", None, True])
def test_bad_severity_rejected(client, sev):
    r = post(client, sev=sev)
    assert r.status_code == 422
    assert r.json()["message"] and r.json()["detail"]


@pytest.mark.parametrize("desc", ["", "   ", "\t\n"])
def test_blank_description_rejected(client, desc):
    r = post(client, desc=desc)
    assert r.status_code == 422
    assert "empty" in r.json()["message"].lower()


def test_blank_patient_rejected(client):
    assert post(client, pid="  ").status_code == 422


def test_description_is_trimmed(client):
    assert post(client, desc="  cough  ").json()["symptom"]["symptom_description"] == "cough"


def test_missing_fields_wrong_types_and_bad_json(client):
    assert client.post("/api/symptoms", json={}).status_code == 422
    assert client.post("/api/symptoms", json={"patient_id": 1, "symptom_description": 2,
                                              "severity": 3}).status_code == 422
    bad = client.post("/api/symptoms", content="{not json",
                      headers={"Content-Type": "application/json"})
    assert bad.status_code == 422 and "JSON" in bad.json()["message"]


def test_unknown_patient_gets_empty_list(client):
    r = client.get("/api/patients/nobody/symptoms")
    assert r.status_code == 200 and r.json() == []


def test_trends_average_per_day_and_ignore_old_data(client):
    conn = connect()
    now = repository.utc_now()
    day = lambda n, h=0: repository.to_ts(now - timedelta(days=n, hours=-h))
    repository.add_symptom(conn, P, "a", 2, day(2))
    repository.add_symptom(conn, P, "b", 6, day(2))
    repository.add_symptom(conn, P, "c", 9, day(1))
    repository.add_symptom(conn, P, "old", 10, day(45))
    conn.close()
    t = client.get(f"/api/patients/{P}/trends?days=30").json()
    assert [p["average_severity"] for p in t["points"]] == [4.0, 9.0]
    assert [p["count"] for p in t["points"]] == [2, 1]
    assert [p["date"] for p in t["points"]] == sorted(p["date"] for p in t["points"])


def test_trends_empty_range_and_bad_days(client):
    assert client.get(f"/api/patients/{P}/trends").json()["points"] == []
    assert client.get(f"/api/patients/{P}/trends?days=0").status_code == 422


def test_summary(client):
    for d, s in [("headache", 4), ("Headache", 8), ("fatigue", 3)]:
        post(client, d, s)
    s = client.get(f"/api/patients/{P}/summary").json()
    assert s["total_logs"] == 3 and s["max_severity"] == 8
    assert s["average_severity"] == 5.0
    assert s["top_symptoms"][0] == {"symptom": "headache", "count": 2}


def test_summary_empty_patient(client):
    s = client.get("/api/patients/nobody/summary").json()
    assert s["total_logs"] == 0 and s["average_severity"] is None
