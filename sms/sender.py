"""SMS sender with support for Telnyx and Twilio.

Validates all messages are PHI-free before sending. Logs sends
without storing message content.
"""

import logging
import re

from sms.config import SMSConfig
from sms.templates import sanitize_message

logger = logging.getLogger(__name__)


def _validate_phone(phone: str) -> str:
    """Validate and normalize a phone number to E.164 format.

    Args:
        phone: Phone number in any common format.

    Returns:
        Normalized E.164 phone number.

    Raises:
        ValueError: If the phone number is invalid.
    """
    digits = re.sub(r"[^\d]", "", phone)
    if digits.startswith("1") and len(digits) == 11:
        return f"+{digits}"
    elif len(digits) == 10:
        return f"+1{digits}"
    elif phone.startswith("+") and len(digits) >= 10:
        return f"+{digits}"
    else:
        raise ValueError(f"Invalid phone number format: {phone}")


class SMSSender:
    """SMS sender supporting Telnyx and Twilio providers.

    All messages are validated to be PHI-free before sending.
    Message content is never logged.
    """

    def __init__(self, config: SMSConfig | None = None) -> None:
        self.config = config or SMSConfig()
        self._telnyx = None
        self._twilio_client = None

    async def initialize(self) -> None:
        """Initialize the SMS provider client."""
        if self.config.provider == "telnyx":
            import telnyx

            telnyx.api_key = self.config.api_key
            self._telnyx = telnyx
            logger.info("Telnyx SMS client initialized")
        elif self.config.provider == "twilio":
            from twilio.rest import Client

            self._twilio_client = Client(
                self.config.twilio_account_sid,
                self.config.twilio_auth_token,
            )
            logger.info("Twilio SMS client initialized")

    async def send(self, to: str, message: str) -> dict:
        """Send an SMS message after PHI validation.

        Args:
            to: Destination phone number.
            message: Message text (must be PHI-free).

        Returns:
            Dict with send status and metadata.

        Raises:
            ValueError: If message contains PHI or phone is invalid.
            RuntimeError: If the provider client is not initialized.
        """
        # HIPAA: Validate message is PHI-free
        sanitize_message(message)

        # Validate and normalize phone number
        to_normalized = _validate_phone(to)
        from_number = _validate_phone(self.config.from_number)

        # Send via configured provider
        if self.config.provider == "telnyx":
            return await self._send_telnyx(to_normalized, from_number, message)
        elif self.config.provider == "twilio":
            return await self._send_twilio(to_normalized, from_number, message)
        else:
            raise RuntimeError(f"Unknown SMS provider: {self.config.provider}")

    async def _send_telnyx(
        self, to: str, from_number: str, message: str
    ) -> dict:
        """Send via Telnyx API."""
        if not self._telnyx:
            raise RuntimeError("Telnyx client not initialized. Call initialize() first.")

        try:
            response = self._telnyx.Message.create(
                from_=from_number,
                to=to,
                text=message,
            )
            msg_id = getattr(response, "id", "unknown")
            logger.info("SMS sent via Telnyx to=%s msg_id=%s", to, msg_id)
            return {
                "status": "sent",
                "to": to,
                "provider": "telnyx",
                "message_id": str(msg_id),
            }
        except Exception as e:
            logger.error("Telnyx SMS send failed: %s", e)
            return {
                "status": "failed",
                "to": to,
                "provider": "telnyx",
                "error": str(e),
            }

    async def _send_twilio(
        self, to: str, from_number: str, message: str
    ) -> dict:
        """Send via Twilio API."""
        if not self._twilio_client:
            raise RuntimeError("Twilio client not initialized. Call initialize() first.")

        try:
            msg = self._twilio_client.messages.create(
                body=message,
                from_=from_number,
                to=to,
            )
            logger.info("SMS sent via Twilio to=%s sid=%s", to, msg.sid)
            return {
                "status": "sent",
                "to": to,
                "provider": "twilio",
                "message_id": msg.sid,
            }
        except Exception as e:
            logger.error("Twilio SMS send failed: %s", e)
            return {
                "status": "failed",
                "to": to,
                "provider": "twilio",
                "error": str(e),
            }

    async def send_confirmation(
        self,
        to: str,
        practice_name: str,
        appointment_date: str,
        appointment_time: str,
        practice_address: str,
        practice_phone: str,
    ) -> dict:
        """Send an appointment confirmation SMS.

        Convenience wrapper that renders the confirmation template
        and sends it.

        Args:
            to: Patient phone number.
            practice_name: Name of the practice.
            appointment_date: Human-readable date.
            appointment_time: Human-readable time.
            practice_address: Office address.
            practice_phone: Office phone number.

        Returns:
            Send result dict.
        """
        from sms.templates import render_confirmation

        message = render_confirmation(
            practice_name, appointment_date, appointment_time,
            practice_address, practice_phone,
        )
        return await self.send(to, message)

    async def close(self) -> None:
        """Clean up resources."""
        self._telnyx = None
        self._twilio_client = None
        logger.info("SMS sender closed")
