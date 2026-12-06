"""FastAPI routes. Validation and HTTP concerns only; SQL is in repository.py."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Path as PathParam, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import repository
from .config import MAX_DESCRIPTION_LENGTH, MAX_PATIENT_ID_LENGTH, MAX_TREND_DAYS, PATIENT_ID_PATTERN
from .database import connect, init_db
from .models import SymptomIn

STATIC = Path(__file__).parent / "static"

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)

LABELS = {
    "patient_id": "Patient ID",
    "symptom_description": "Symptom description",
    "severity": "Severity",
    "days": "days",
}

PatientId = Annotated[
    str,
    PathParam(
        min_length=1,
        max_length=MAX_PATIENT_ID_LENGTH,
        pattern=PATIENT_ID_PATTERN,
        description="Patient identifier used in the URL path.",
    ),
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="HealthTrack",
    description="Patient symptom logging API.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    # The auto-generated docs load Swagger UI from a CDN, so they are exempt.
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        response.headers["Content-Security-Policy"] = CSP
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def get_conn():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    """Keep FastAPI's `detail` list and add a readable top-level `message`."""
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = first.get("loc", ())
    field = str(loc[-1]) if loc else "request"
    label = LABELS.get(field, field.replace("_", " ").capitalize())
    kind = first.get("type", "")
    raw = str(first.get("msg", "")).replace("Value error, ", "")

    if kind == "json_invalid":
        message = "The request body is not valid JSON."
    elif kind == "missing":
        message = f"{label} is required."
    elif field == "severity":
        message = "Severity must be a whole number from 1 to 10."
    elif field == "days":
        message = f"The days parameter must be a whole number from 1 to {MAX_TREND_DAYS}."
    elif field == "patient_id":
        if "empty" in raw:
            message = "Patient ID must not be empty."
        else:
            message = (
                "Patient ID must be 1-64 characters using letters, numbers, "
                "dots, underscores or hyphens."
            )
    elif field == "symptom_description":
        if "empty" in raw:
            message = "Symptom description must not be empty."
        elif "characters or fewer" in raw:
            message = f"Symptom description must be {MAX_DESCRIPTION_LENGTH} characters or fewer."
        else:
            message = f"Symptom description {raw}."
    else:
        message = f"{label} {raw}."
    return JSONResponse(
        status_code=422,
        content={"message": message, "detail": jsonable_encoder(errors)},
    )


@app.post("/api/symptoms", status_code=201)
def add_symptom(body: SymptomIn, conn=Depends(get_conn)):
    saved = repository.add_symptom(
        conn, body.patient_id, body.symptom_description, body.severity
    )
    return {"message": "Symptom logged.", "symptom": saved}


@app.get("/api/patients/{patient_id}/symptoms")
def get_symptoms(patient_id: PatientId, conn=Depends(get_conn)):
    # An unknown but well-formed patient -> empty list (not 404):
    # "no logs yet" is a normal state.
    return repository.list_symptoms(conn, patient_id)


@app.get("/api/patients/{patient_id}/trends")
def get_trends(
    patient_id: PatientId,
    days: int = Query(30, ge=1, le=MAX_TREND_DAYS),
    conn=Depends(get_conn),
):
    return repository.daily_trends(conn, patient_id, days)


@app.get("/api/patients/{patient_id}/summary")
def get_summary(patient_id: PatientId, conn=Depends(get_conn)):
    return repository.summary(conn, patient_id)


@app.get("/health", include_in_schema=False)
def health():
    """Liveness probe for local tooling and hosting platforms."""
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
