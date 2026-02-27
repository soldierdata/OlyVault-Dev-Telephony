"""Tool: Check available appointment slots."""

import logging
from datetime import date, datetime, timedelta

from scheduling.base import SchedulingBackend
from scheduling.models import TimeSlot

logger = logging.getLogger(__name__)


async def check_availability_tool(
    scheduling: SchedulingBackend,
    start_date: str,
    end_date: str | None = None,
    procedure_type: str | None = None,
    preferred_time: str | None = None,
) -> dict:
    """Check available appointment slots.

    Args:
        scheduling: The active scheduling backend.
        start_date: ISO date string (YYYY-MM-DD).
        end_date: ISO date string. Defaults to 14 days from start.
        procedure_type: Optional procedure type filter.
        preferred_time: "morning", "afternoon", or "any".

    Returns:
        Dict with available slots formatted for the LLM.
    """
    try:
        start = date.fromisoformat(start_date)
    except ValueError:
        # Try tomorrow as fallback
        start = date.today() + timedelta(days=1)

    if end_date:
        try:
            end = date.fromisoformat(end_date)
        except ValueError:
            end = start + timedelta(days=14)
    else:
        end = start + timedelta(days=14)

    # Ensure we don't search in the past
    if start < date.today():
        start = date.today() + timedelta(days=1)
    if end < start:
        end = start + timedelta(days=14)

    logger.info(
        "Checking availability: %s to %s, procedure=%s, time_pref=%s",
        start, end, procedure_type, preferred_time,
    )

    slots = await scheduling.get_available_slots(
        start_date=start,
        end_date=end,
        procedure_type=procedure_type,
    )

    # Filter by time preference
    if preferred_time and preferred_time != "any":
        filtered: list[TimeSlot] = []
        for slot in slots:
            hour = slot.start_time.hour
            if preferred_time == "morning" and hour < 12:
                filtered.append(slot)
            elif preferred_time == "afternoon" and hour >= 12:
                filtered.append(slot)
        slots = filtered

    # Limit to top 10 slots for the LLM
    slots = slots[:10]

    if not slots:
        return {
            "available": False,
            "message": "No available slots found for the requested period.",
            "suggestion": "Try expanding the date range or checking different days.",
        }

    formatted_slots = []
    for slot in slots:
        formatted_slots.append({
            "slot_id": slot.id,
            "provider": slot.provider_name,
            "date": slot.formatted_date(),
            "time": slot.formatted_time(),
            "start_time": slot.start_time.isoformat(),
            "end_time": slot.end_time.isoformat(),
            "duration_minutes": slot.duration_minutes,
        })

    return {
        "available": True,
        "count": len(formatted_slots),
        "slots": formatted_slots,
    }
