# Atithi OS — Healthcare Edition (V1)

A runnable MVP of the WhatsApp-native routing backend described in the Atithi OS
V1 product report: patients message on WhatsApp, the AI layer parses intent in
multiple languages, tags priority, routes the request to the right departmental
queue, replies instantly, and auto-escalates anything a nurse doesn't
acknowledge inside its SLA.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://localhost:8000 for the staff dashboard + WhatsApp simulator, and
http://localhost:8000/docs for the OpenAPI explorer.

Sign in with the demo account `admin` / `atithi-dev` (override via `STAFF_USERS`).

```bash
pytest        # 60 tests
ruff check .  # lint
```

## Configuration

Everything runs with zero configuration; each integration switches on when its
credentials appear. Copy `.env.example` to `.env` for the full list.

| Variable | Effect when set |
| --- | --- |
| `DATABASE_URL` | Use Postgres instead of the default local SQLite file |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_WHATSAPP_FROM` | Proactive messages are really delivered; the auth token also enforces inbound webhook signature checks |
| `OPENAI_API_KEY` | Enables the LLM classifier for messages the rules are unsure about |
| `SESSION_SECRET` / `STAFF_USERS` / `STAFF_API_KEY` | Staff login credentials and machine API key (`STAFF_AUTH_DISABLED=1` opens the dashboard for demos) |

`GET /health` reports which mode each subsystem is in.

## What V1 does

| Report capability | Implementation |
| --- | --- |
| WhatsApp-native interface | `POST /webhooks/whatsapp` accepts Twilio form payloads and replies with TwiML; signature verified when `TWILIO_AUTH_TOKEN` is set |
| Multilingual engine | `app/core/intents.py` — English/Hinglish/Devanagari-script handling, per-language reply templates in `app/core/replies.py` |
| Intent parsing & priority tagging | Rule engine emitting intent, track, department, priority and the matched terms (auditable); critical clinical phrases outrank comfort requests in the same message |
| Hospitality & amenity track | Routes to housekeeping/dietary/maintenance desks; dietary restrictions from the patient chart are surfaced on food requests |
| Clinical coordination track | Device alarms and symptoms page the patient's assigned nurse directly, bypassing the generic call bell |
| Escalation protocol | Background worker sweeps every 15s; unacknowledged tickets past their SLA (60s critical / 5m urgent / 30m routine) escalate to the floor manager and notify the patient |
| Automated triage | Schedule questions are answered entirely by AI from HIS data — no ticket lands on a staff queue |
| Pre-admission / post-discharge | Front-desk and telehealth tracks; a reported pain score ≥7 flags an anomaly for human review |
| Predictive analytics | `GET /api/analytics` — volume by hour/department, auto-answer rate, SLA breaches, staffing recommendations |
| Integration layer | `app/core/his.py` is the single seam over HIS/EHR (in-memory fixture, swap for HL7/FHIR) |

## Beyond the report

- **Persistence** — SQLAlchemy models (`app/core/db.py`) for tickets, outbound messages and an audit log; SQLite locally, Postgres via `DATABASE_URL`.
- **Real WhatsApp delivery** — Twilio REST for platform-initiated messages, TwiML for webhook replies, kept strictly separate so a patient is never messaged twice (`app/core/messaging.py`). Delivery failures are recorded, never raised into the routing path.
- **LLM classifier** — consulted only when the rule engine is unsure, and never allowed to downgrade a priority the rules flagged as clinical (`app/core/llm.py`). With no key configured it is pure rules.
- **Staff auth & audit** — signed session cookies for humans, `X-API-Key` for duty devices, and every acknowledge/resolve/escalation written to the audit log (`GET /api/audit`).

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/webhooks/whatsapp` | Twilio inbound webhook (TwiML response) |
| POST | `/webhooks/whatsapp/simulate` | JSON entrypoint used by the dashboard simulator |
| GET | `/api/tickets?department=&status=` | Departmental queues |
| POST | `/api/tickets/{id}/acknowledge` \| `/resolve` | Staff actions (resolve sends the patient a completion message) |
| POST | `/api/escalations/sweep` | Force an SLA sweep |
| GET | `/api/analytics`, `/api/departments/load`, `/api/outbound`, `/api/audit` | Ops views, outbound WhatsApp log and staff audit trail |
| POST | `/auth/login` \| `/auth/logout`, GET `/auth/me` | Staff session management |

All `/api/*` routes require a staff session cookie or `X-API-Key`; the patient
webhook is authenticated by Twilio signature instead.

## Architecture

```
WhatsApp ──▶ /webhooks/whatsapp ──▶ RoutingEngine ──▶ TicketStore ──▶ dashboards
                                     │  ├─ llm.classify()       (rules first, LLM only when unsure)
                                     │  ├─ his.HISClient        (patient, ward, nurse, rounds)
                                     │  ├─ replies.compose()    (calm, no medical advice)
                                     │  └─ messaging            (TwiML inline / Twilio proactive)
                                     └─▶ SLA worker ──▶ floor-manager escalation
```

## Remaining gaps before real patients

- No schema migrations yet (tables are created on boot) — add Alembic before the first production schema change.
- Staff passwords come from an env var in plaintext; move to hashed credentials in the database or hospital SSO.
- PHI is stored unencrypted and messages are logged verbatim — encryption at rest, retention limits and a DPA with the WhatsApp provider are required for HIPAA/DPDP.
- The SLA sweep runs in-process; with multiple workers it needs a single scheduler (or an advisory lock) to avoid duplicate escalations.
