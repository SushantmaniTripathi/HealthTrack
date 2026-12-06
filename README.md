# HealthTrack — Patient Symptom Tracker (Aiden AI Build)

HealthTrack is a small web application that lets a patient log symptoms, review their
history in chronological order, and show their doctor a severity trend and summary.

> This is a demo built with synthetic data. It is a symptom log, not a medical device and
> not medical advice.

---

## Requirement coverage

| Level | Requirement | Implementation |
|---|---|---|
| Must | Data model with patient ID, description, severity 1–10, timestamp | `app/database.py` schema + `app/repository.py` |
| Must | API endpoint to submit entries, rejecting empty descriptions and severity outside 1–10 | `POST /api/symptoms` — `app/models.py` validation |
| Must | Retrieve all logs for a patient, sorted by timestamp | `GET /api/patients/{id}/symptoms` — ascending, `id` breaks ties |
| Should | Front end to enter symptoms and view them in a table | `app/static/index.html`, `app/static/app.js` |
| Should | Front-end error handling with user feedback | Network, non-2xx, and malformed-response handling in `api()` |
| Could | Line chart of severity trends over time | 30-day average severity chart (ECharts, served locally) |
| Extra | Doctor-facing summary and print / save-as-PDF view | `GET /api/patients/{id}/summary` + print stylesheet |

---

## Architecture

The app is a single FastAPI service that also serves the front end. There is no build
step and no JavaScript toolchain.

```
Browser (app/static)
   │  fetch JSON
   ▼
FastAPI routes (app/main.py)        routing, HTTP errors, security headers
   ▼
Pydantic models (app/models.py)     input validation and normalisation
   ▼
Repository (app/repository.py)      all SQL, ordering, aggregation
   ▼
SQLite (app/database.py)            schema, connection, migrations-lite
```

Each layer has one job:

- **Routes** translate HTTP to function calls and shape error responses. They contain no SQL.
- **Models** own validation rules so every entry point gets the same treatment.
- **Repository** owns every SQL statement, which keeps queries reviewable in one file.
- **Database** owns the connection and schema.

`app/config.py` holds the database path and the shared limits (description length,
patient-ID pattern, maximum trend window) so validation stays consistent.

---

## Tech stack

- **Python 3.10+**, **FastAPI**, **Pydantic v2**
- **SQLite** through the standard library — no database server to install
- **Vanilla HTML/CSS/JavaScript** — no framework, no bundler
- **Apache ECharts 5.5.1**, vendored at `app/static/vendor/echarts.min.js` so the chart
  works offline and does not depend on a CDN

---

## Project structure

```
healthtrack/
├── app/
│   ├── config.py           settings and shared validation limits
│   ├── database.py         SQLite connection and schema
│   ├── models.py           request validation (Pydantic)
│   ├── repository.py       all SQL: writes, ordered reads, trends, summary
│   ├── main.py             FastAPI routes, error handler, security headers
│   ├── seed.py             optional synthetic demo data
│   └── static/
│       ├── index.html
│       ├── styles.css
│       ├── app.js
│       └── vendor/echarts.min.js
├── tests/
│   ├── conftest.py         fresh temporary database per test
│   ├── test_api.py         endpoint behaviour
│   ├── test_validation.py  validation and hardening edge cases
│   └── test_repository.py  persistence-layer unit tests
├── .github/workflows/ci.yml
├── pyproject.toml
├── requirements.txt
└── README.md
```

---

## Setup and run

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m app.seed          # optional demo data
.\.venv\Scripts\python -m uvicorn app.main:app --reload
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed                          # optional demo data
uvicorn app.main:app --reload
```

Then open:

- App: <http://127.0.0.1:8000/>
- Interactive API docs: <http://127.0.0.1:8000/docs>

The SQLite file is created automatically as `healthtrack.db` in the project root.
Override it with the `HEALTHTRACK_DB` environment variable, for example:

```powershell
$env:HEALTHTRACK_DB = "C:\temp\healthtrack-test.db"
```

All dependencies, including the test tooling, are pinned to exact versions in
`requirements.txt`, so a fresh install reproduces the same environment.

---

## Tests

```bash
python -m pytest
python -m pytest --cov=app --cov-report=term-missing
```

**50 tests**, all passing. Coverage is **95% overall** and **100%** for `config.py`,
`database.py`, `models.py` and `repository.py` (`main.py` is 95%). `seed.py` is a
standalone demo helper and is not unit-tested.

The suite covers:

- storing and reading back entries, with every field present
- ascending timestamp order, patient filtering, and stable ordering when timestamps tie
- severity `1` and `10` accepted; `0`, `11`, `-1`, `5.5`, `"5"`, `None` and `true` rejected
- empty, whitespace-only, non-string and overly long descriptions
- patient-ID trimming, invalid characters, over-length values, and invalid IDs in the URL
- malformed JSON, missing fields and wrong types
- unknown patients returning an empty list rather than an error
- 30-day trend averaging, exclusion of old data and future-dated rows, empty ranges and window bounds
- summary totals, averages, maximums, case-insensitive symptom counts and the empty state
- security headers, `Cache-Control: no-store` on API responses, and static assets being served
- the `/health` liveness endpoint

CI runs the same suite on Python 3.10 and 3.12 for every push and pull request
(`.github/workflows/ci.yml`).

---

## API

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/api/symptoms` | Add an entry. Returns `201` with `message` and the saved `symptom`. |
| `GET` | `/api/patients/{id}/symptoms` | All logs for one patient, oldest first (`timestamp`, then `id`). |
| `GET` | `/api/patients/{id}/trends?days=30` | Average severity per UTC day, ascending. `days` is 1–365. |
| `GET` | `/api/patients/{id}/summary` | Totals, average, maximum, top 3 symptoms, first and last log. |
| `GET` | `/health` | Liveness probe used by local tooling and hosting platforms. Returns `{"status":"ok"}`. |

### Submit an entry

```bash
curl -X POST http://127.0.0.1:8000/api/symptoms \
  -H "Content-Type: application/json" \
  -d '{"patient_id":"demo-patient-001","symptom_description":"headache","severity":5}'
```

```json
{
  "message": "Symptom logged.",
  "symptom": {
    "id": 9,
    "patient_id": "demo-patient-001",
    "symptom_description": "headache",
    "severity": 5,
    "timestamp": "2026-12-06T01:50:00.123456Z"
  }
}
```

### Read history

```bash
curl http://127.0.0.1:8000/api/patients/demo-patient-001/symptoms
```

A valid patient with no logs returns `200 []`. That is a normal state, not an error.

### Validation errors

Invalid input returns `422` with FastAPI's `detail` list plus a readable top-level
`message`:

```json
{
  "message": "Severity must be a whole number from 1 to 10.",
  "detail": [ ... ]
}
```

Validation rules, applied after trimming:

| Field | Rule |
|---|---|
| `patient_id` | 1–64 characters, `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` |
| `symptom_description` | 1–200 characters, must not be blank |
| `severity` | Whole number from 1 to 10, no coercion from strings, floats or booleans |

---

## Data model

```sql
CREATE TABLE symptom_logs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id          TEXT    NOT NULL CHECK (length(patient_id) > 0),
    symptom_description TEXT    NOT NULL CHECK (length(symptom_description) > 0),
    severity            INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 10),
    timestamp           TEXT    NOT NULL
);

CREATE INDEX idx_patient_time ON symptom_logs (patient_id, timestamp);
```

The database enforces the same constraints as the API, so bad data cannot be inserted
even if a future code path bypasses validation.

---

## Key decisions and trade-offs

- **SQLite instead of a server database.** Zero setup makes the project easy to run and
  review. The trade-off is that SQLite serialises writes, which is fine for a single-user
  demo but not for a production multi-patient service.
- **Server-generated UTC timestamps.** The client cannot forge or backdate a log, and every
  timestamp is directly comparable. The trade-off is that a patient cannot record a symptom
  that started earlier; adding an optional `symptom_started_at` is the natural next step.
- **Timestamps stored as fixed-width ISO-8601 text.** That format sorts chronologically
  with a plain string comparison, which keeps the SQL simple and the index useful. All
  values are UTC; the browser converts them to local time for display.
- **Strict validation, mirrored on the client.** The API is the source of truth. The browser
  repeats the checks so mistakes are caught before a round trip, but it never replaces
  server-side validation. `StrictInt` is deliberate: silently turning `"5"` or `true` into
  `5` would hide caller bugs.
- **Ascending history with `id` as a tie-breaker.** A clinical timeline reads oldest to
  newest, and the tie-breaker makes ordering deterministic when two entries share a
  timestamp.
- **Trend is one point per UTC day.** Days with no logs are omitted rather than plotted as
  zero, because zero would falsely suggest the patient had no symptoms. The chart therefore
  shows "no data" honestly.
- **Unknown patient is an empty list, not a 404.** "No logs yet" is a valid state for a new
  patient. Malformed patient IDs are still rejected with `422`, which separates "no data"
  from "bad request".
- **Vanilla front end and a vendored chart library.** No build step, no package manager and
  no network dependency at runtime. The trade-off is less component structure than a
  framework would provide, which is reasonable at this size.
- **No authentication, by design.** The brief explicitly excludes it. See the security
  notes below before putting any real health data in this app.

---

## Edge cases handled

- blank, whitespace-only or over-length descriptions
- severity outside 1–10, decimals, numeric strings and booleans
- blank patient IDs, illegal characters, over-length IDs, and IDs that would break routing
  (for example an ID containing `/`)
- unknown patients, and patients whose only logs are older than the trend window
- equal timestamps, and future-dated rows that must not enter a trend
- network failure, non-2xx responses, unreadable response bodies and stale responses when
  the patient is switched quickly
- empty history, empty summary and empty chart states
- repeated submits while a request is in flight

---

## Security notes

- Every SQL statement is parameterised; there is no string-built SQL.
- Input is length-limited and charset-restricted before it reaches the database.
- Responses set `Content-Security-Policy`, `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`.
- API responses are marked `Cache-Control: no-store` so symptom data is not cached by
  intermediaries.
- No secrets are stored in the repository. The database path is configuration, not a
  credential.
- **Not production-ready for real patient data:** there is no authentication, authorisation,
  encryption at rest, audit log or rate limiting. Those are out of scope for this brief.

---

## AI usage

AI assistance was used during development, as permitted by the brief. This section records
it honestly.

- **Tool used:** Claude (Anthropic).
- **What it helped with:** the initial FastAPI route scaffolding, the Pydantic validation
  models, the SQL queries, the first draft of the test suite, and the front-end layout and
  CSS.
- **What I reviewed and changed myself:** reviewed every file; ran the full test suite
  locally; exercised the form in the browser, including invalid input, an unreachable
  server and a malformed response; tightened validation (strict integers, patient-ID
  charset, description length cap); added security headers, the CI workflow and the
  vendored chart library; and rewrote this README so it matches the code.
- **Verification:** `python -m pytest` passes all 50 tests, and the coverage numbers quoted
  above come from `python -m pytest --cov=app`.

---

## Limitations and out of scope

- No user authentication or multi-tenant isolation
- No editing or deleting entries (an append-only log is intentional)
- No deployment configuration, container or hosted environment
- No integration with external health systems
- Single SQLite file; not intended for concurrent multi-user production use

---

## License

Application code is provided for evaluation purposes. Apache ECharts is distributed under
the Apache License 2.0; its licence header is retained in
`app/static/vendor/echarts.min.js`.
