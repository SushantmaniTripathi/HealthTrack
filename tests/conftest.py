import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Fresh temporary database per test.
    monkeypatch.setenv("HEALTHTRACK_DB", str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c
