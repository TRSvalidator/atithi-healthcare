"""Inbound WhatsApp webhook (Twilio-compatible form payload)."""

from __future__ import annotations

import re
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Form, Response

from app.core.auth import StaffUser, current_staff
from app.core.router import engine
from app.core.security import verify_twilio_signature

router = APIRouter(prefix="/webhooks", tags=["whatsapp"])


def _strip_channel(value: str) -> str:
    """Reduce `whatsapp:+91 90000 00001` to the canonical `+919000000001`."""
    digits = re.sub(r"\D", "", value.replace("whatsapp:", ""))
    return f"+{digits}" if digits else ""


def _twiml(body: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{escape(body)}</Message></Response>"
    )


@router.post("/whatsapp", dependencies=[verify_twilio_signature])
async def inbound_whatsapp(
    From: str = Form(...),
    Body: str = Form(...),
) -> Response:
    """Accept a patient message and reply with TwiML."""
    result = engine.handle_message(_strip_channel(From), Body.strip())
    return Response(content=_twiml(result.reply), media_type="application/xml")


@router.post("/whatsapp/simulate")
async def simulate(payload: dict, staff: StaffUser = Depends(current_staff)) -> dict:
    """JSON-friendly entrypoint used by the dashboard simulator and tests."""
    result = engine.handle_message(
        _strip_channel(str(payload.get("from", ""))),
        str(payload.get("body", "")).strip(),
    )
    return {
        "reply": result.reply,
        "classification": result.classification.model_dump(),
        "ticket": result.ticket.model_dump(),
    }
