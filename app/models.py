"""Request validation models and shared field rules."""
import re

from pydantic import BaseModel, Field, StrictInt, field_validator

from .config import MAX_DESCRIPTION_LENGTH, MAX_PATIENT_ID_LENGTH, PATIENT_ID_PATTERN

_PATIENT_ID_RE = re.compile(PATIENT_ID_PATTERN)


class SymptomIn(BaseModel):
    patient_id: str = Field(max_length=MAX_PATIENT_ID_LENGTH)
    symptom_description: str
    # StrictInt: 5.5 and "5" are rejected instead of silently coerced.
    severity: StrictInt = Field(ge=1, le=10)

    @field_validator("patient_id")
    @classmethod
    def valid_patient_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be empty")
        if not _PATIENT_ID_RE.fullmatch(value):
            raise ValueError(
                "may only contain letters, numbers, dots, underscores and hyphens"
            )
        return value

    @field_validator("symptom_description")
    @classmethod
    def valid_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be empty")
        if len(value) > MAX_DESCRIPTION_LENGTH:
            raise ValueError(f"must be {MAX_DESCRIPTION_LENGTH} characters or fewer")
        return value
