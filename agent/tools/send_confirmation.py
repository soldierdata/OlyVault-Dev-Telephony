"""Tool: Send SMS appointment confirmation."""

import logging
import os

from sms.sender import SMSSender
from sms.config import SMSConfig

logger = logging.getLogger(__name__)


async def send_confirmation_tool(
    phone_number: str,
    appointment_date: str,
    appointment_time: str,
    sms_sender: SMSSender | None = None,
) -> dict:
    """Send a HIPAA-safe SMS confirmation to the patient.

    Should be called immediately after a successful booking.

    Args:
        phone_number: Patient's phone number.
        appointment_date: Human-readable date (e.g., "Tuesday, March 5th").
        appointment_time: Human-readable time (e.g., "2:30 PM").
        sms_sender: Pre-initialized SMS sender (optional).

    Returns:
        Dict with send result.
    """
    practice_name = os.getenv("PRACTICE_NAME", "Smile Dental")
    practice_address = os.getenv("PRACTICE_ADDRESS", "")
    practice_phone = os.getenv("PRACTICE_PHONE", "")

    logger.info(
        "Sending SMS confirmation to %s for %s at %s",
        phone_number, appointment_date, appointment_time,
    )

    try:
        if sms_sender is None:
            sms_sender = SMSSender(SMSConfig())
            await sms_sender.initialize()

        result = await sms_sender.send_confirmation(
            to=phone_number,
            practice_name=practice_name,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            practice_address=practice_address,
            practice_phone=practice_phone,
        )

        if result.get("status") == "sent":
            logger.info("SMS confirmation sent successfully")
            return {
                "success": True,
                "message": "Confirmation text sent to the patient.",
            }
        else:
            logger.warning("SMS send returned non-sent status: %s", result)
            return {
                "success": False,
                "message": "Could not send confirmation text, but the appointment is still booked.",
            }

    except ValueError as e:
        # PHI validation failure
        logger.error("HIPAA violation prevented SMS send: %s", e)
        return {
            "success": False,
            "message": "Confirmation text could not be sent due to content validation.",
        }
    except Exception as e:
        logger.error("SMS send error: %s", e)
        return {
            "success": False,
            "message": "Could not send confirmation text, but the appointment is still booked.",
        }
