"""Validation, edge-case and hardening tests for the HTTP layer."""
from datetime import timedelta

import pytest

from app import repository
from app.database import connect

P = "patient-1"


def post(client, desc="headache", sev=5, pid=P):
    return client.post(
        "/api/symptoms",
        json={"patient_id": pid, "symptom_description": desc, "severity": sev},
    )


def test_description_length_boundary(client):
    assert post(client, "x" * 200).status_code == 201

    too_long = post(client, "x" * 201)
    assert too_long.status_code == 422
    assert "200" in too_long.json()["message"]


@pytest.mark.parametrize(
    "pid",
    ["a/b", "has space", "bang!", "..", ".hidden", "a" * 65, "a\tb"],
)
def test_invalid_patient_ids_rejected(client, pid):
    response = post(client, pid=pid)
    assert response.status_code == 422
    assert "Patient ID" in response.json()["message"]


def test_patient_and_description_are_trimmed(client):
    saved = post(client, desc="  cough  ", pid="  patient-1  ").json()["symptom"]
    assert saved["symptom_description"] == "cough"
    assert saved["patient_id"] == "patient-1"


def test_invalid_patient_id_in_path_is_rejected(client):
    for path in ("/api/patients/%20/symptoms", "/api/patients/" + "a" * 65 + "/symptoms"):
        response = client.get(path)
        assert response.status_code == 422
        assert "Patient ID" in response.json()["message"]


def test_unknown_but_valid_patient_is_an_empty_list(client):
    assert client.get("/api/patients/nobody/symptoms").json() == []


def test_trend_window_bounds(client):
    assert client.get(f"/api/patients/{P}/trends?days=1").status_code == 200
    assert client.get(f"/api/patients/{P}/trends?days=365").status_code == 200

    for days in (0, 366, "abc"):
        response = client.get(f"/api/patients/{P}/trends?days={days}")
        assert response.status_code == 422
        assert "days" in response.json()["message"]


def test_trends_exclude_future_logs(client):
    conn = connect()
    now = repository.utc_now()
    repository.add_symptom(conn, P, "today", 3, repository.to_ts(now))
    repository.add_symptom(conn, P, "tomorrow", 9, repository.to_ts(now + timedelta(days=1)))
    conn.close()

    points = client.get(f"/api/patients/{P}/trends?days=30").json()["points"]
    assert [p["average_severity"] for p in points] == [3.0]


def test_security_headers_are_present(client):
    page = client.get("/")
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in page.headers["content-security-policy"]


def test_api_responses_are_not_cached(client):
    assert client.get(f"/api/patients/{P}/symptoms").headers["cache-control"] == "no-store"


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_frontend_assets_are_served(client):
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/vendor/echarts.min.js").status_code == 200


def test_unicode_description_is_supported(client):
    saved = post(client, "dor de cabeça 🤕").json()["symptom"]
    assert saved["symptom_description"] == "dor de cabeça 🤕"
