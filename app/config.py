"""Application settings and shared validation limits."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "healthtrack.db"

# Patient IDs are used in URL paths, so they are restricted to a URL-safe
# charset. Leading character must be alphanumeric to avoid ids like "..".
PATIENT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
MAX_PATIENT_ID_LENGTH = 64
MAX_DESCRIPTION_LENGTH = 200
MAX_TREND_DAYS = 365


def db_path() -> str:
    """Resolved at call time so tests can point at a temporary database."""
    return os.environ.get("HEALTHTRACK_DB") or str(DEFAULT_DB_PATH)
