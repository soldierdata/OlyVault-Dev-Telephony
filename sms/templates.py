"""HIPAA-safe SMS message templates.

CRITICAL HIPAA RULE: SMS messages must NEVER include Protected Health
Information (PHI). Only practice name, appointment date/time, address,
and generic instructions are permitted.

NO procedure type, NO symptoms, NO diagnosis, NO insurance info.
"""

import re

# Fields that must NEVER appear in any SMS message
PHI_FIELDS: list[str] = [
    "patient_name",
    "diagnosis",
    "procedure_type",
    "procedure",
    "symptoms",
    "insurance",
    "insurance_id",
    "dob",
    "date_of_birth",
    "ssn",
    "social_security",
    "health_condition",
    "medication",
    "treatment",
    "medical_record",
    "tooth_number",
    "tooth",
]

# Patterns that indicate PHI presence
PHI_PATTERNS: list[re.Pattern] = [
    re.compile(r"\b\d{3}-?\d{2}-?\d{4}\b"),  # SSN
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),  # Date of birth
    re.compile(r"\b[A-Z]{2,3}\d{6,12}\b"),  # Insurance ID
    re.compile(r"\btooth\s*#?\s*\d+\b", re.IGNORECASE),  # Tooth numbers
]

# Medical/dental terms that should not appear in SMS
MEDICAL_TERMS: list[str] = [
    "cavity",
    "filling",
    "root canal",
    "crown",
    "extraction",
    "abscess",
    "gingivitis",
    "periodontitis",
    "tooth decay",
    "dental implant",
    "braces",
    "orthodontic",
    "oral surgery",
    "wisdom tooth",
    "toothache",
    "bleeding gums",
    "infection",
    "antibiotic",
    "swelling",
    "x-ray",
    "radiograph",
    "diagnosis",
    "cleaning",
    "prophylaxis",
    "scaling",
    "whitening",
    "veneer",
    "denture",
    "retainer",
    "fluoride",
    "sealant",
]


def validate_no_phi(message: str) -> bool:
    """Check that a message contains no detectable PHI.

    Args:
        message: The SMS message text to validate.

    Returns:
        True if the message is safe (no PHI detected).
    """
    lower_msg = message.lower()

    # Check for medical terms
    for term in MEDICAL_TERMS:
        if term in lower_msg:
            return False

    # Check for PHI patterns
    for pattern in PHI_PATTERNS:
        if pattern.search(message):
            return False

    return True


def sanitize_message(message: str) -> str:
    """Validate a message is PHI-free. Raises ValueError if PHI is detected.

    Args:
        message: The SMS message text.

    Returns:
        The message unchanged if it passes validation.

    Raises:
        ValueError: If PHI is detected in the message.
    """
    if not validate_no_phi(message):
        raise ValueError(
            "HIPAA VIOLATION: SMS message contains Protected Health Information. "
            "SMS messages must not include medical terms, diagnoses, procedures, "
            "insurance IDs, SSNs, or dates of birth."
        )
    return message


def render_confirmation(
    practice_name: str,
    appointment_date: str,
    appointment_time: str,
    practice_address: str,
    practice_phone: str,
) -> str:
    """Render an appointment confirmation SMS.

    Args:
        practice_name: Name of the dental practice.
        appointment_date: Human-readable date (e.g., "Tuesday, March 5th").
        appointment_time: Human-readable time (e.g., "2:30 PM").
        practice_address: Office address.
        practice_phone: Office phone number.

    Returns:
        HIPAA-safe confirmation message.
    """
    message = (
        f"Your appointment at {practice_name} is confirmed for "
        f"{appointment_date} at {appointment_time}. "
        f"Location: {practice_address}. "
        f"Questions? Call {practice_phone}. "
        f"Reply STOP to unsubscribe."
    )
    return sanitize_message(message)


def render_cancellation(
    practice_name: str,
    practice_phone: str,
) -> str:
    """Render an appointment cancellation SMS.

    Args:
        practice_name: Name of the dental practice.
        practice_phone: Office phone number.

    Returns:
        HIPAA-safe cancellation message.
    """
    message = (
        f"Your appointment at {practice_name} has been cancelled. "
        f"To reschedule, call {practice_phone}. "
        f"Reply STOP to unsubscribe."
    )
    return sanitize_message(message)


def render_reminder(
    practice_name: str,
    appointment_date: str,
    appointment_time: str,
    practice_phone: str,
) -> str:
    """Render an appointment reminder SMS.

    Args:
        practice_name: Name of the dental practice.
        appointment_date: Human-readable date.
        appointment_time: Human-readable time.
        practice_phone: Office phone number.

    Returns:
        HIPAA-safe reminder message.
    """
    message = (
        f"Reminder: You have an appointment at {practice_name} on "
        f"{appointment_date} at {appointment_time}. "
        f"To reschedule, call {practice_phone}. "
        f"Reply STOP to unsubscribe."
    )
    return sanitize_message(message)
