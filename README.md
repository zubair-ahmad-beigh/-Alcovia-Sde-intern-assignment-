# Alcovia Assistant Tool API

A Python backend service that exposes authorization-checked tools for an assistant serving Alcovia students, parents, and coaches. It reads the supplied JSON datasets, returns role-appropriate information, and supports limited actions without sending external notifications.

## Contents

- [Features](#features)
- [Technology](#technology)
- [Project structure](#project-structure)
- [Setup and run](#setup-and-run)
- [API](#api)
- [Authorization and privacy](#authorization-and-privacy)
- [Persistence and business rules](#persistence-and-business-rules)
- [Tests](#tests)
- [Limitations and decisions](#limitations-and-decisions)

## Features

- Eight assistant tools for student lookup, roadmaps, sessions, progress, FAQs, rescheduling, coach escalation, and feedback.
- Role-based access for teens, parents, and coaches, enforced by the API.
- Family-safe session responses; private internal session notes are not returned.
- Session rescheduling and internal actions recorded locally for later requests.
- `GET /tools` publishes tool descriptions and argument schemas; `POST /reset` restores fixture-backed state.

## Technology

- Python 3.11+
- FastAPI and Uvicorn
- Pydantic request validation
- Pytest and FastAPI `TestClient`
- Python standard library for JSON files, date/time handling, atomic file replacement, and timezone support

Dependency versions are declared in `requirements.txt`.

## Project structure

```text
.
├── app/
│   └── main.py              # API routes, authorization, business rules, persistence
├── data/                    # Assignment JSON fixtures (read-only at runtime)
├── tests/
│   └── test_api.py          # API, sample-call, security, persistence, reset tests
├── runtime/                 # Generated session state and action log (git-ignored)
├── ASSIGNMENT.md            # Original assignment brief
├── requirements.txt         # Python dependencies
├── README.md
└── .gitignore
```

## Setup and run

Prerequisites: Python 3.11 or newer and pip.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

The service runs locally at `http://127.0.0.1:8000`. Interactive OpenAPI documentation is available at `/docs` through FastAPI.

## API

Tool requests use this envelope:

```json
{
  "caller_id": "P001",
  "role": "parent",
  "args": {}
}
```

Successful calls return `{ "ok": true, "data": ... }`. Application-level failures return `{ "ok": false, "error": { "code": "...", "message": "..." } }`. The application uses `forbidden`, `not_found`, and `invalid_request` for its current authorization, lookup, and argument errors. Invalid request bodies rejected by Pydantic/FastAPI use FastAPI's standard validation response.

| Endpoint | Arguments in `args` | Purpose |
|---|---|---|
| `POST /tools/list_students` | Optional `name` | List only students accessible to the caller; filter by name substring. |
| `POST /tools/get_roadmap` | `student_id` | Return the student's roadmap and milestones. |
| `POST /tools/list_sessions` | `student_id`; optional `status`: `upcoming` or `past` | List sessions chronologically. If omitted, include both. |
| `POST /tools/get_progress` | `student_id`; optional inclusive `from` and `to` dates (`YYYY-MM-DD`) | Return progress entries within the date range. |
| `POST /tools/search_faqs` | `query` | Search FAQ questions and answers; internal FAQs are coach-only. |
| `POST /tools/reschedule_session` | `session_id`, `new_datetime` (ISO datetime) | Reschedule an accessible scheduled session when business rules permit. |
| `POST /tools/escalate_to_coach` | `student_id`, `reason`, `summary` | Create an internal task for the assigned coach. |
| `POST /tools/log_feedback` | `student_id`, `text` | Record feedback for an accessible student. |

A sample successful response, matching the supplied student-list example:

```json
{
  "ok": true,
  "data": {
    "students": [
      {
        "student_id": "ST001",
        "name": "Ishaan Verma",
        "grade": 8,
        "coach_id": "C01",
        "status": "active"
      }
    ]
  }
}
```

`GET /tools` returns the eight tool names, model-oriented descriptions, and JSON schemas under `parameters`. `POST /reset` returns `{ "ok": true, "data": { "reset": true } }`, removes persisted session changes, and clears the action log.

## Authorization and privacy

- **Teen:** may access only their own student record.
- **Parent:** must be linked to the student in both the parent and student fixture records.
- **Coach:** the student must appear in the coach's assigned student list, and the student's coach ID must match the caller.

The caller identity and role are resolved from the fixture data on each call. Supplying or changing a `student_id` does not grant access. Session results contain `summary_for_family` as `summary` and never expose `internal_note`. Internal FAQ records are returned only to coach callers. Escalations and feedback are stored without sending notifications.

## Persistence and business rules

The current business time comes from `data/meta.json` (`2026-12-21T10:00:00+05:30`); the system clock is not used for session decisions. IDs are compared after trimming and case normalization. Naive session timestamps are interpreted in `Asia/Kolkata`; timestamps with offsets retain their represented instant. Progress dates accept ISO dates and `DD/MM/YYYY`; malformed entries are skipped.

Successful reschedules update `runtime/state.json` using atomic replacement, so later requests and a service restart see the changed session. Successful actions append JSON records to `runtime/actions_log.jsonl`. Both runtime files are excluded from Git. Reset reloads original fixture data and clears these runtime changes and records without editing the fixtures.

The FAQs conflict: F002 requires 24 hours' notice and allows two reschedules per student per month; later F017 says 12 hours and three per month, without stating that it replaces F002. The implementation takes the stricter F002 limits as a fail-safe. Notice is measured between the current time in `meta.json` and the original session start; the requested replacement time must also be in the future. Only scheduled sessions can be moved. Monthly usage is counted against the month of the requested new date.

## Tests

Run the suite from the project root:

```powershell
python -m pytest -v
python -m pytest -q
```

The current suite has **9 tests** and was verified with both commands: **9 passed, 0 failed**. It covers the supplied sample calls, authorization boundaries, session privacy, rescheduling constraints, persistence across module reload, reset, tool discovery, and fixture integrity.

## Limitations and decisions

- The FAQ rescheduling conflict remains unresolved in the source data; the conservative F002 interpretation is documented above.
- Persistence uses local JSON files and is designed for this single-process assignment service; it does not coordinate concurrent writers across multiple worker processes.
- FAQ search is lexical token overlap, not semantic search. Queries without matching terms return no results.
- Synthetic contact details included in assignment fixtures remain as supplied; the service does not return them from tool responses.
