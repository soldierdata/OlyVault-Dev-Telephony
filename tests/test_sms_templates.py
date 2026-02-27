"""Tests that SMS templates never contain PHI.

These tests are critical for HIPAA compliance — they verify that
no matter what data is passed to the templates, PHI cannot leak
into outbound SMS messages.
"""

import pytest

from sms.templates import (
    MEDICAL_TERMS,
    PHI_FIELDS,
    render_cancellation,
    render_confirmation,
    render_reminder,
    sanitize_message,
    validate_no_phi,
)


class TestConfirmationTemplate:
    """Tests for the appointment confirmation SMS template."""

    def test_basic_confirmation(self):
        """Should render a valid confirmation message."""
        msg = render_confirmation(
            practice_name="Smile Dental",
            appointment_date="Tuesday, March 5th",
            appointment_time="2:30 PM",
            practice_address="123 Main St",
            practice_phone="555-123-4567",
        )
        assert "Smile Dental" in msg
        assert "Tuesday, March 5th" in msg
        assert "2:30 PM" in msg
        assert "123 Main St" in msg
        assert "STOP" in msg

    def test_no_phi_in_confirmation(self):
        """Confirmation should never contain PHI."""
        msg = render_confirmation(
            practice_name="Smile Dental",
            appointment_date="Tuesday, March 5th",
            appointment_time="2:30 PM",
            practice_address="123 Main St",
            practice_phone="555-123-4567",
        )
        assert validate_no_phi(msg)

    def test_confirmation_with_special_chars(self):
        """Should handle special characters in practice name."""
        msg = render_confirmation(
            practice_name="Dr. O'Brien's Family Dental & Orthodontics",
            appointment_date="Monday",
            appointment_time="9:00 AM",
            practice_address="456 Oak Ave, Suite 200",
            practice_phone="(555) 999-0000",
        )
        assert validate_no_phi(msg)


class TestCancellationTemplate:
    """Tests for the appointment cancellation SMS template."""

    def test_basic_cancellation(self):
        """Should render a valid cancellation message."""
        msg = render_cancellation(
            practice_name="Smile Dental",
            practice_phone="555-123-4567",
        )
        assert "cancelled" in msg.lower()
        assert "Smile Dental" in msg
        assert "STOP" in msg

    def test_no_phi_in_cancellation(self):
        """Cancellation should never contain PHI."""
        msg = render_cancellation("Smile Dental", "555-123-4567")
        assert validate_no_phi(msg)


class TestReminderTemplate:
    """Tests for the appointment reminder SMS template."""

    def test_basic_reminder(self):
        """Should render a valid reminder message."""
        msg = render_reminder(
            practice_name="Smile Dental",
            appointment_date="Tomorrow",
            appointment_time="10:00 AM",
            practice_phone="555-123-4567",
        )
        assert "Reminder" in msg
        assert "Smile Dental" in msg
        assert "Tomorrow" in msg
        assert "10:00 AM" in msg

    def test_no_phi_in_reminder(self):
        """Reminder should never contain PHI."""
        msg = render_reminder("Smile Dental", "Monday", "3 PM", "555-1234")
        assert validate_no_phi(msg)


class TestPhiValidation:
    """Test that PHI validation catches all types of PHI."""

    @pytest.mark.parametrize("phi_content", [
        "Your cleaning appointment is confirmed",
        "Reminder for your root canal",
        "Your filling procedure is scheduled",
        "Crown prep appointment confirmed",
        "Extraction scheduled for Tuesday",
        "Your abscess treatment is at 3 PM",
        "Whitening session confirmed",
    ])
    def test_medical_terms_detected(self, phi_content):
        """All medical/dental terms should be detected as PHI."""
        assert not validate_no_phi(phi_content)

    @pytest.mark.parametrize("phi_content", [
        "Patient SSN: 123-45-6789",
        "DOB: 01/15/1990",
        "Insurance: DEN123456789",
        "Tooth #14 needs work",
    ])
    def test_phi_patterns_detected(self, phi_content):
        """PHI patterns (SSN, DOB, insurance ID) should be detected."""
        assert not validate_no_phi(phi_content)

    def test_sanitize_raises_on_phi(self):
        """sanitize_message should raise ValueError when PHI is present."""
        with pytest.raises(ValueError, match="HIPAA VIOLATION"):
            sanitize_message("Your cavity treatment is at 3 PM")

    def test_sanitize_passes_safe_message(self):
        """sanitize_message should pass safe messages through."""
        safe = "Your appointment at Smile Dental is confirmed. Reply STOP."
        assert sanitize_message(safe) == safe

    def test_all_medical_terms_covered(self):
        """Every medical term in the list should be detected."""
        for term in MEDICAL_TERMS:
            msg = f"Your {term} is scheduled"
            assert not validate_no_phi(msg), f"Failed to detect: '{term}'"

    def test_phi_fields_not_in_templates(self):
        """Template output should never contain any PHI field names."""
        msg = render_confirmation(
            "Smile Dental", "Tuesday", "2:30 PM", "123 Main St", "555-1234"
        )
        lower_msg = msg.lower()
        for field in PHI_FIELDS:
            assert field not in lower_msg, f"PHI field '{field}' found in template"
