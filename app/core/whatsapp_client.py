"""Outbound WhatsApp delivery via Twilio.

Sending is enabled only when `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and
`TWILIO_WHATSAPP_FROM` are all configured; otherwise messages are recorded in
the outbound log with status `logged` so the app is fully usable without
credentials. Delivery failures never break the patient-facing request path —
they are recorded as `failed` for the ops dashboard to surface.
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)


class WhatsAppSender:
    """Thin wrapper over the Twilio REST client."""

    def __init__(self) -> None:
        self._client = None

    @property
    def from_number(self) -> str | None:
        number = os.environ.get("TWILIO_WHATSAPP_FROM")
        if not number:
            return None
        return number if number.startswith("whatsapp:") else f"whatsapp:{number}"

    @property
    def enabled(self) -> bool:
        return bool(
            os.environ.get("TWILIO_ACCOUNT_SID")
            and os.environ.get("TWILIO_AUTH_TOKEN")
            and self.from_number
        )

    def _get_client(self):
        if self._client is None:
            from twilio.rest import Client

            self._client = Client(
                os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
            )
        return self._client

    def send(self, to: str, body: str) -> tuple[str | None, str]:
        """Return `(provider_sid, delivery_status)`."""
        if not self.enabled:
            return None, "logged"
        destination = to if to.startswith("whatsapp:") else f"whatsapp:{to}"
        try:
            message = self._get_client().messages.create(
                from_=self.from_number, to=destination, body=body
            )
        except Exception:  # noqa: BLE001 - delivery must never break routing
            logger.exception("Twilio delivery failed for %s", destination)
            return None, "failed"
        return message.sid, message.status or "queued"


sender = WhatsAppSender()
