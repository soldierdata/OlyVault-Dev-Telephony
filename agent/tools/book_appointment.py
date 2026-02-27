"""Tool: Book a confirmed appointment."""

import logging
from datetime import datetime

from scheduling.base import SchedulingBackend
from scheduling.models import PatientInfo, SlotUnavailableError, TimeSlot

logger = logging.getLogger(__name__)


async def book_appointment_tool(
    scheduling: SchedulingBackend,
    slot_id: str,
    patient_name: str,
    patient_phone: str,
    is_new_patient: bool,
    procedure_type: str,
    notes: str = "",
    _slots_cache: dict | None = None,
) -> dict:
    """Book a confirmed appointment slot.

    This should only be called after the caller has verbally confirmed
    all appointment details.

    Args:
        scheduling: The active scheduling backend.
        slot_id: ID of the time slot to book.
        patient_name: Full name of the patient.
        patient_phone: Patient's phone number.
        is_new_patient: Whether this is a new patient.
        procedure_type: Type of dental procedure.
        notes: Additional notes from the caller.
        _slots_cache: Internal cache of previously fetched slots.

    Returns:
        Dict with booking confirmation or error.
    """
    logger.info(
        "Booking appointment: slot=%s patient=%s procedure=%s",
        slot_id, patient_name, procedure_type,
    )

    patient = PatientInfo(
        name=patient_name,
        phone=patient_phone,
        is_new_patient=is_new_patient,
    )

    # Try to find the slot from cache or reconstruct
    slot = None
    if _slots_cache and slot_id in _slots_cache:
        slot = _slots_cache[slot_id]

    if slot is None:
        # Parse slot ID to reconstruct the TimeSlot
        # Format: "lc_providerId_datetime" or "od_provNum_datetime" or "nh_id"
        parts = slot_id.split("_", 2)
        if len(parts) >= 3:
            provider_id = parts[1]
            try:
                start_time = datetime.fromisoformat(parts[2])
            except ValueError:
                return {
                    "success": False,
                    "error": f"Invalid slot ID format: {slot_id}",
                }

            # Get duration based on procedure type
            from scheduling.local_calendar import PROCEDURE_DURATIONS

            duration_min = PROCEDURE_DURATIONS.get(procedure_type, 30)
            from datetime import timedelta

            slot = TimeSlot(
                id=slot_id,
                provider_id=provider_id,
                provider_name="",
                start_time=start_time,
                end_time=start_time + timedelta(minutes=duration_min),
            )
        else:
            return {
                "success": False,
                "error": f"Could not resolve slot ID: {slot_id}",
            }

    try:
        appointment = await scheduling.book_appointment(
            slot=slot,
            patient=patient,
            procedure_type=procedure_type,
            notes=notes,
        )

        logger.info(
            "Appointment booked: id=%s for %s at %s",
            appointment.id, patient_name, slot.start_time,
        )

        return {
            "success": True,
            "appointment_id": appointment.id,
            "provider": slot.provider_name,
            "date": slot.formatted_date(),
            "time": slot.formatted_time(),
            "procedure": procedure_type,
            "patient_name": patient_name,
            "is_new_patient": is_new_patient,
        }

    except SlotUnavailableError:
        logger.warning("Slot %s is no longer available", slot_id)
        return {
            "success": False,
            "error": (
                "That time slot is no longer available. "
                "Please check availability again for updated options."
            ),
        }
    except Exception as e:
        logger.error("Failed to book appointment: %s", e)
        return {
            "success": False,
            "error": f"Booking failed: {str(e)}",
        }
