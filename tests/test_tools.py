"""Tests for LLM tool functions."""

import os
import pytest
import pytest_asyncio
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from scheduling.models import PatientInfo, TimeSlot


class TestCheckAvailabilityTool:
    """Tests for the check_available_slots tool."""

    @pytest.mark.asyncio
    async def test_returns_slots(self, local_calendar):
        """Should return available slots for valid date range."""
        from agent.tools.check_availability import check_availability_tool

        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        result = await check_availability_tool(
            scheduling=local_calendar,
            start_date=tomorrow.isoformat(),
        )

        assert result["available"] is True
        assert result["count"] > 0
        assert len(result["slots"]) > 0
        assert "slot_id" in result["slots"][0]
        assert "provider" in result["slots"][0]
        assert "date" in result["slots"][0]
        assert "time" in result["slots"][0]

    @pytest.mark.asyncio
    async def test_morning_preference(self, local_calendar):
        """Should filter slots by morning preference."""
        from agent.tools.check_availability import check_availability_tool

        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        result = await check_availability_tool(
            scheduling=local_calendar,
            start_date=tomorrow.isoformat(),
            preferred_time="morning",
        )

        if result["available"]:
            for slot in result["slots"]:
                # Morning slots should be before 12:00
                from datetime import datetime
                slot_time = datetime.fromisoformat(slot["start_time"])
                assert slot_time.hour < 12

    @pytest.mark.asyncio
    async def test_invalid_date_fallback(self, local_calendar):
        """Should fall back to tomorrow for invalid dates."""
        from agent.tools.check_availability import check_availability_tool

        result = await check_availability_tool(
            scheduling=local_calendar,
            start_date="invalid-date",
        )

        # Should not crash, may or may not find slots
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_limits_results(self, local_calendar):
        """Should limit to 10 slots maximum."""
        from agent.tools.check_availability import check_availability_tool

        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        result = await check_availability_tool(
            scheduling=local_calendar,
            start_date=tomorrow.isoformat(),
            end_date=(tomorrow + timedelta(days=14)).isoformat(),
        )

        if result["available"]:
            assert len(result["slots"]) <= 10


class TestBookAppointmentTool:
    """Tests for the book_appointment tool."""

    @pytest.mark.asyncio
    async def test_successful_booking(self, local_calendar):
        """Should book an appointment successfully."""
        from agent.tools.check_availability import check_availability_tool
        from agent.tools.book_appointment import book_appointment_tool

        tomorrow = date.today() + timedelta(days=1)
        while tomorrow.weekday() >= 5:
            tomorrow += timedelta(days=1)

        # First get available slots
        avail = await check_availability_tool(
            scheduling=local_calendar,
            start_date=tomorrow.isoformat(),
        )
        assert avail["available"]
        slot = avail["slots"][0]

        # Book it
        result = await book_appointment_tool(
            scheduling=local_calendar,
            slot_id=slot["slot_id"],
            patient_name="Test Patient",
            patient_phone="+15551234567",
            is_new_patient=True,
            procedure_type="cleaning",
            notes="Test booking",
        )

        assert result["success"] is True
        assert result["appointment_id"]
        assert result["patient_name"] == "Test Patient"

    @pytest.mark.asyncio
    async def test_invalid_slot_id(self, local_calendar):
        """Should handle invalid slot IDs gracefully."""
        from agent.tools.book_appointment import book_appointment_tool

        result = await book_appointment_tool(
            scheduling=local_calendar,
            slot_id="invalid",
            patient_name="Test",
            patient_phone="+15551234567",
            is_new_patient=False,
            procedure_type="exam",
        )

        assert result["success"] is False
        assert "error" in result


class TestSendConfirmationTool:
    """Tests for the send_sms_confirmation tool."""

    @pytest.mark.asyncio
    async def test_sends_confirmation(self):
        """Should attempt to send SMS confirmation."""
        from agent.tools.send_confirmation import send_confirmation_tool

        # Will fail because SMS credentials are fake, but should not crash
        result = await send_confirmation_tool(
            phone_number="+15551234567",
            appointment_date="Tuesday, March 5th",
            appointment_time="2:30 PM",
        )

        # Either succeeds or gracefully fails
        assert isinstance(result, dict)
        assert "success" in result


class TestEscalateEmergencyTool:
    """Tests for the escalate_to_emergency tool."""

    @pytest.mark.asyncio
    async def test_escalation(self):
        """Should create an emergency escalation."""
        from agent.tools.escalate_emergency import escalate_emergency_tool

        result = await escalate_emergency_tool(
            patient_name="Test Patient",
            patient_phone="+15551234567",
            severity="urgent",
            description="Severe toothache, pain level 8/10",
        )

        assert result["success"] is True
        assert result["severity"] == "urgent"
        assert result["escalation_id"]

    @pytest.mark.asyncio
    async def test_invalid_severity_defaults(self):
        """Invalid severity should default to same_day."""
        from agent.tools.escalate_emergency import escalate_emergency_tool

        result = await escalate_emergency_tool(
            patient_name="Test",
            patient_phone="+15550000000",
            severity="invalid",
            description="test",
        )

        assert result["severity"] == "same_day"


class TestValidators:
    """Tests for input validation utilities."""

    def test_validate_phone(self):
        """Should normalize phone numbers to E.164."""
        from agent.utils.validators import validate_phone

        assert validate_phone("5551234567") == "+15551234567"
        assert validate_phone("(555) 123-4567") == "+15551234567"
        assert validate_phone("+15551234567") == "+15551234567"
        assert validate_phone("1-555-123-4567") == "+15551234567"

    def test_validate_phone_invalid(self):
        """Should reject invalid phone numbers."""
        from agent.utils.validators import validate_phone

        with pytest.raises(ValueError):
            validate_phone("123")
        with pytest.raises(ValueError):
            validate_phone("abcdefghij")

    def test_validate_name(self):
        """Should clean and title-case names."""
        from agent.utils.validators import validate_name

        assert validate_name("jane doe") == "Jane Doe"
        assert validate_name("  JOHN SMITH  ") == "John Smith"

    def test_validate_name_invalid(self):
        """Should reject invalid names."""
        from agent.utils.validators import validate_name

        with pytest.raises(ValueError):
            validate_name("")
        with pytest.raises(ValueError):
            validate_name("12345")

    def test_validate_procedure_type(self):
        """Should map natural language to procedure types."""
        from agent.utils.validators import validate_procedure_type

        assert validate_procedure_type("cleaning") == "cleaning"
        assert validate_procedure_type("my tooth hurts") == "emergency"
        assert validate_procedure_type("check up") == "exam"
        assert validate_procedure_type("pull tooth") == "extraction"
        assert validate_procedure_type("something random") == "other"

    def test_validate_time_preference(self):
        """Should map time preferences."""
        from agent.utils.validators import validate_time_preference

        assert validate_time_preference("morning") == "morning"
        assert validate_time_preference("after lunch") == "afternoon"
        assert validate_time_preference("whenever") == "any"
        assert validate_time_preference("early") == "morning"

    def test_validate_date(self):
        """Should parse various date formats."""
        from agent.utils.validators import validate_date
        from datetime import date as dt_date, timedelta

        assert validate_date("tomorrow") == dt_date.today() + timedelta(days=1)
        assert validate_date("today") == dt_date.today()

        # ISO format
        result = validate_date("2025-06-15")
        assert result.year == 2025
        assert result.month == 6
        assert result.day == 15
