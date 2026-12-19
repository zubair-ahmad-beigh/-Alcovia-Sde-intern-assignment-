# Alcovia assistant tool API

FastAPI implementation of the eight backend tools for the Alcovia take-home. Python 3.11+, FastAPI, Pydantic, pytest.

## Run

`python -m pip install -r requirements.txt`
`python -m uvicorn app.main:app --reload`

Run tests: `python -m pytest -q`

## Endpoints

All tool calls use `POST /tools/{tool_name}` with `{ "caller_id": "...", "role": "teen|parent|coach", "args": {} }`. Responses use `{ok,data}` or `{ok:false,error:{code,message}}`.

Tools: `list_students`, `get_roadmap`, `list_sessions`, `get_progress`, `search_faqs`, `reschedule_session`, `escalate_to_coach`, `log_feedback`. `GET /tools` returns tool schemas; `POST /reset` restores original in-memory fixtures and clears runtime state/action records.

## Data and decisions

`meta.json` provides the sole business clock (2026-12-21 10:00 IST). IDs are trimmed and case-insensitive; timestamps normalize naive values as Asia/Kolkata and aware values by offset. Progress supports ISO and day/month/year dates, skips malformed entries and uses inclusive bounds. Original fixtures are read only; successful session changes are atomically stored in `runtime/state.json`; actions append to `runtime/actions_log.jsonl`.

The FAQ has conflicting reschedule policies: F002 (24 hours and 2 per month) and later F017 (12 hours and 3 per month). Neither includes an explicit supersession notice. We enforce the stricter policy (24 hours, 2 per calendar month) as a fail-safe until the product owner clarifies; this prevents accepting a move disallowed by either entry. Month counting uses the requested new session month.

Authorization is centralized by role and checked on every student/session operation. Parent access requires the student to be in the parent's links and the reverse relationship to agree; coach access checks both assignment and student's coach ID. Teen access is self-only. Session responses expose family summaries only, never internal notes. Internal FAQs are coach-only. Actions create records without sending notifications.

## Coverage and limitations

The test suite exercises each tool family, role checks, session privacy, action persistence, reset, tool discovery, and fixture integrity. Runtime JSON persistence is intended for this single-process exercise; concurrent multi-process writers are outside scope. FAQ matching is lexical and returns no result when no terms overlap.
