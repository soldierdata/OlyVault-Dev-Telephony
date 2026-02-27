"""Tests for the PHI sanitizer — ensures no PHI can leak through."""

import pytest

from agent.utils.phi_sanitizer import (
    contains_phi,
    redact_phi,
    sanitize_dict,
    sanitize_for_logging,
    sanitize_for_sms,
    ALLOWED_EXTERNAL_FIELDS,
)


class TestContainsPhi:
    """Tests for PHI detection."""

    def test_detects_ssn(self):
        """Should detect Social Security numbers."""
        assert contains_phi("My SSN is 123-45-6789")
        assert contains_phi("SSN: 123456789")

    def test_detects_dob(self):
        """Should detect dates of birth."""
        assert contains_phi("DOB: 01/15/1990")
        assert contains_phi("Born on 3/5/85")

    def test_detects_insurance_id(self):
        """Should detect insurance ID patterns."""
        assert contains_phi("Insurance ID: DEN123456789")
        assert contains_phi("Policy: ABC12345678")

    def test_detects_medical_terms(self):
        """Should detect dental/medical terminology."""
        assert contains_phi("Patient has a cavity")
        assert contains_phi("Scheduled for root canal")
        assert contains_phi("Needs extraction of wisdom tooth")
        assert contains_phi("Diagnosed with gingivitis")
        assert contains_phi("Has an abscess")
        assert contains_phi("Prescribed antibiotic for infection")

    def test_detects_tooth_numbers(self):
        """Should detect tooth number references."""
        assert contains_phi("Tooth #14 needs attention")
        assert contains_phi("tooth 31 is fractured")

    def test_safe_text_passes(self):
        """Safe text should not be flagged as PHI."""
        assert not contains_phi("Your appointment is confirmed for Tuesday at 2:30 PM")
        assert not contains_phi("Thank you for calling Smile Dental")
        assert not contains_phi("Reply STOP to unsubscribe")

    def test_appointment_details_safe(self):
        """Standard appointment confirmations should pass."""
        msg = (
            "Your appointment at Smile Dental is confirmed for "
            "Tuesday, March 5th at 2:30 PM. "
            "Location: 123 Main St. Questions? Call 555-123-4567."
        )
        assert not contains_phi(msg)


class TestRedactPhi:
    """Tests for PHI redaction."""

    def test_redacts_ssn(self):
        """Should replace SSNs with [REDACTED]."""
        result = redact_phi("SSN is 123-45-6789")
        assert "123-45-6789" not in result
        assert "[REDACTED]" in result

    def test_redacts_medical_terms(self):
        """Should replace medical terms with [REDACTED]."""
        result = redact_phi("Patient needs a root canal")
        assert "root canal" not in result
        assert "[REDACTED]" in result

    def test_preserves_safe_text(self):
        """Should not alter safe text."""
        safe_text = "Appointment confirmed for Tuesday at 2:30 PM"
        assert redact_phi(safe_text) == safe_text


class TestSanitizeDict:
    """Tests for dictionary sanitization."""

    def test_keeps_allowed_fields(self):
        """Should keep fields in the allowlist."""
        data = {
            "appointment_date": "Tuesday, March 5th",
            "appointment_time": "2:30 PM",
            "practice_name": "Smile Dental",
            "patient_name": "Jane Doe",
            "diagnosis": "cavity",
        }
        result = sanitize_dict(data)

        assert "appointment_date" in result
        assert "appointment_time" in result
        assert "practice_name" in result
        assert "patient_name" not in result
        assert "diagnosis" not in result

    def test_removes_phi_fields(self):
        """Should remove fields not in the allowlist."""
        data = {
            "ssn": "123-45-6789",
            "insurance_id": "DEN123456",
            "status": "sent",
        }
        result = sanitize_dict(data)
        assert "ssn" not in result
        assert "insurance_id" not in result
        assert "status" in result

    def test_custom_allowlist(self):
        """Should use custom allowlist when provided."""
        data = {"a": 1, "b": 2, "c": 3}
        result = sanitize_dict(data, allowed_fields={"a", "c"})
        assert result == {"a": 1, "c": 3}


class TestSanitizeForLogging:
    """Tests for log sanitization."""

    def test_redacts_phi_values(self):
        """Should redact PHI values but keep keys."""
        data = {
            "patient_name": "Jane Doe",
            "diagnosis": "Has a cavity in tooth #14",
            "status": "booked",
        }
        result = sanitize_for_logging(data)
        assert result["status"] == "booked"
        assert result["diagnosis"] == "[REDACTED]"

    def test_handles_nested_dicts(self):
        """Should sanitize nested dictionaries."""
        data = {
            "status": "ok",
            "patient": {
                "diagnosis": "root canal needed",
            },
        }
        result = sanitize_for_logging(data)
        assert result["patient"]["diagnosis"] == "[REDACTED]"


class TestSanitizeForSms:
    """Tests for SMS-specific sanitization."""

    def test_safe_message_passes(self):
        """Safe messages should pass through."""
        msg = "Your appointment at Smile Dental is confirmed for Tuesday at 2:30 PM."
        assert sanitize_for_sms(msg) == msg

    def test_phi_message_raises(self):
        """Messages with PHI should raise ValueError."""
        with pytest.raises(ValueError, match="HIPAA VIOLATION"):
            sanitize_for_sms("Your root canal appointment is confirmed")

    def test_medical_terms_blocked(self):
        """All medical terms should be blocked in SMS."""
        medical_terms = [
            "cavity", "filling", "root canal", "crown", "extraction",
            "abscess", "gingivitis", "toothache", "infection",
        ]
        for term in medical_terms:
            with pytest.raises(ValueError):
                sanitize_for_sms(f"Your {term} appointment is at 3 PM")
