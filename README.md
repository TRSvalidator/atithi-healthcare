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

```bash
pytest        # 31 tests
ruff check .  # lint
```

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
| Integration layer | `app/core/his.py` is the single seam over HIS/EHR (in-memory fixture in V1, swap for HL7/FHIR) |

## API

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/webhooks/whatsapp` | Twilio inbound webhook (TwiML response) |
| POST | `/webhooks/whatsapp/simulate` | JSON entrypoint used by the dashboard simulator |
| GET | `/api/tickets?department=&status=` | Departmental queues |
| POST | `/api/tickets/{id}/acknowledge` \| `/resolve` | Staff actions (resolve sends the patient a completion message) |
| POST | `/api/escalations/sweep` | Force an SLA sweep |
| GET | `/api/analytics`, `/api/departments/load`, `/api/outbound` | Ops views and the outbound WhatsApp log |

## Architecture

```
WhatsApp ──▶ /webhooks/whatsapp ──▶ RoutingEngine ──▶ TicketStore ──▶ dashboards
                                     │  ├─ intents.classify()   (intent + priority + language)
                                     │  ├─ his.HISClient        (patient, ward, nurse, rounds)
                                     │  └─ replies.compose()    (calm, no medical advice)
                                     └─▶ SLA worker ──▶ floor-manager escalation
```

## Production gaps (deliberate for V1)

- State is in-process (`app/core/store.py`) — needs Postgres + Redis for multi-worker deploys.
- Outbound WhatsApp messages are logged, not sent — wire the Twilio/Meta Cloud API client in `TicketStore.log_outbound`.
- The classifier is a rule engine, chosen for auditability; `classify()` is the seam for an LLM/fine-tuned model, ideally with the rules kept as a safety net for critical phrases.
- No authn/authz on staff endpoints, no audit trail, no PHI encryption at rest — all required before touching real patient data (HIPAA/DPDP).
