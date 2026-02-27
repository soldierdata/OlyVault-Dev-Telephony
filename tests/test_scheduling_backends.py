"""Tests for all three scheduling backends."""

import pytest
import pytest_asyncio
from datetime import date, datetime, timedelta

from scheduling.models import PatientInfo, SlotUnavailableError, TimeSlot


class TestLocalCalendarBackend:
    """Tests for the local calendar scheduling backend."""

    @pytest.mark.asyncio
    async def test_get_available_slots(self, local_calendar):
        """Should return available time slots."""
        tomorrow = date.today() + timedelta(days=1)
        # Skip weekends
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(
            start_date=tomorrow,
            end_date=tomorrow,
        )
        assert len(slots) > 0
        assert all(s.is_available for s in slots)

    @pytest.mark.asyncio
    async def test_get_available_slots_with_procedure_filter(self, local_calendar):
        """Should filter slots by procedure type."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(
            start_date=tomorrow,
            end_date=tomorrow,
            procedure_type="cleaning",
        )
        assert len(slots) > 0

    @pytest.mark.asyncio
    async def test_get_available_slots_with_provider_filter(self, local_calendar):
        """Should filter slots by provider."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(
            start_date=tomorrow,
            end_date=tomorrow,
            provider_id="prov_smith",
        )
        assert len(slots) > 0
        assert all(s.provider_id == "prov_smith" for s in slots)

    @pytest.mark.asyncio
    async def test_book_appointment(self, local_calendar, sample_patient):
        """Should successfully book an appointment."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(tomorrow, tomorrow)
        assert len(slots) > 0

        slot = slots[0]
        appointment = await local_calendar.book_appointment(
            slot=slot,
            patient=sample_patient,
            procedure_type="cleaning",
            notes="Test booking",
        )

        assert appointment.id
        assert appointment.patient.name == "Jane Doe"
        assert appointment.procedure_type == "cleaning"
        assert appointment.status == "scheduled"

    @pytest.mark.asyncio
    async def test_double_booking_prevented(self, local_calendar, sample_patient):
        """Should raise SlotUnavailableError for conflicting bookings."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(tomorrow, tomorrow)
        slot = slots[0]

        # First booking succeeds
        await local_calendar.book_appointment(
            slot=slot, patient=sample_patient, procedure_type="exam"
        )

        # Second booking should fail
        with pytest.raises(SlotUnavailableError):
            await local_calendar.book_appointment(
                slot=slot,
                patient=PatientInfo(name="Another Patient", phone="+15559999999"),
                procedure_type="exam",
            )

    @pytest.mark.asyncio
    async def test_cancel_appointment(self, local_calendar, sample_patient):
        """Should cancel an appointment."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(tomorrow, tomorrow)
        slot = slots[0]

        apt = await local_calendar.book_appointment(
            slot=slot, patient=sample_patient, procedure_type="exam"
        )
        result = await local_calendar.cancel_appointment(apt.id)
        assert result is True

    @pytest.mark.asyncio
    async def test_get_next_available(self, local_calendar):
        """Should find the next available slot."""
        slot = await local_calendar.get_next_available("cleaning")
        assert slot is not None
        assert slot.start_time > datetime.now()

    @pytest.mark.asyncio
    async def test_get_appointments(self, local_calendar, sample_patient):
        """Should retrieve appointments in a date range."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        slots = await local_calendar.get_available_slots(tomorrow, tomorrow)
        await local_calendar.book_appointment(
            slot=slots[0], patient=sample_patient, procedure_type="exam"
        )

        appointments = await local_calendar.get_appointments(
            tomorrow, tomorrow + timedelta(days=1)
        )
        assert len(appointments) >= 1

    @pytest.mark.asyncio
    async def test_weekend_no_slots(self, local_calendar):
        """No slots should be available on weekends."""
        # Find next Saturday
        today = date.today()
        days_until_saturday = (5 - today.weekday()) % 7
        if days_until_saturday == 0:
            days_until_saturday = 7
        saturday = today + timedelta(days=days_until_saturday)

        slots = await local_calendar.get_available_slots(saturday, saturday)
        assert len(slots) == 0

    @pytest.mark.asyncio
    async def test_blocked_time_removes_slots(self, local_calendar):
        """Blocked times should remove slots from availability."""
        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        # Get slots before blocking
        slots_before = await local_calendar.get_available_slots(
            tomorrow, tomorrow, provider_id="prov_smith"
        )

        # Block morning hours
        from datetime import time as dt_time

        block_start = datetime.combine(tomorrow, dt_time(8, 0))
        block_end = datetime.combine(tomorrow, dt_time(12, 0))
        await local_calendar.add_blocked_time(
            "prov_smith", block_start, block_end, "Morning off"
        )

        # Get slots after blocking
        slots_after = await local_calendar.get_available_slots(
            tomorrow, tomorrow, provider_id="prov_smith"
        )

        assert len(slots_after) < len(slots_before)


class TestSchedulingFactory:
    """Tests for the scheduling backend factory."""

    def test_creates_local_calendar(self):
        """Factory should create LocalCalendarBackend when configured."""
        import os
        os.environ["SCHEDULING_BACKEND"] = "local_calendar"

        from scheduling.factory import create_scheduling_backend
        from scheduling.local_calendar import LocalCalendarBackend

        backend = create_scheduling_backend()
        assert isinstance(backend, LocalCalendarBackend)

    def test_invalid_backend_raises(self):
        """Factory should raise ValueError for unknown backends."""
        import os
        os.environ["SCHEDULING_BACKEND"] = "nonexistent"

        from scheduling.factory import create_scheduling_backend

        with pytest.raises(ValueError, match="Unknown scheduling backend"):
            create_scheduling_backend()

        # Reset
        os.environ["SCHEDULING_BACKEND"] = "local_calendar"
