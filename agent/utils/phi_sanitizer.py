"""PHI sanitizer — strips/redacts Protected Health Information.

Ensures no PHI leaves the local network. Applied to SMS messages,
webhook payloads, and any remotely-accessible logs.

Uses a combination of regex patterns and allowlist approach:
only explicitly allowed fields pass through; everything else is redacted.
"""

import re
from typing import Any

# Fields that ARE allowed to be sent externally
ALLOWED_EXTERNAL_FIELDS: set[str] = {
    "appointment_date",
    "appointment_time",
    "practice_name",
    "practice_address",
    "practice_phone",
    "message_id",
    "status",
    "provider",  # SMS provider, not healthcare provider
    "error",
    "type",
}

# PHI detection patterns
PHI_PATTERNS: dict[str, re.Pattern] = {
    "ssn": re.compile(r"\b\d{3}-?\d{2}-?\d{4}\b"),
    "dob": re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),
    "insurance_id": re.compile(r"\b[A-Z]{2,3}\d{6,12}\b"),
    "tooth_number": re.compile(r"\btooth\s*#?\s*\d+\b", re.IGNORECASE),
}

# Medical/dental terms that indicate PHI in free text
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
    "pain",
    "swelling",
    "x-ray",
    "radiograph",
    "diagnosis",
    "periodontal",
    "endodontic",
    "prosthetic",
    "denture",
    "veneer",
    "occlusion",
]

REDACTED = "[REDACTED]"


def contains_phi(text: str) -> bool:
    """Check if text contains any PHI patterns or medical terms.

    Args:
        text: Text to scan for PHI.

    Returns:
        True if PHI is detected.
    """
    lower_text = text.lower()

    # Check medical terms
    for term in MEDICAL_TERMS:
        if term in lower_text:
            return True

    # Check regex patterns
    for pattern in PHI_PATTERNS.values():
        if pattern.search(text):
            return True

    return False


def redact_phi(text: str) -> str:
    """Replace all detected PHI patterns with [REDACTED].

    Args:
        text: Text to redact.

    Returns:
        Text with PHI replaced by [REDACTED].
    """
    result = text

    # Redact regex-matched patterns
    for name, pattern in PHI_PATTERNS.items():
        result = pattern.sub(REDACTED, result)

    # Redact medical terms (case-insensitive)
    for term in MEDICAL_TERMS:
        compiled = re.compile(re.escape(term), re.IGNORECASE)
        result = compiled.sub(REDACTED, result)

    return result


def sanitize_dict(
    data: dict[str, Any],
    allowed_fields: set[str] | None = None,
) -> dict[str, Any]:
    """Filter a dict to only contain allowed fields.

    Any field not in the allowlist is removed entirely.

    Args:
        data: Dictionary to sanitize.
        allowed_fields: Set of field names to keep. Defaults to
            ALLOWED_EXTERNAL_FIELDS.

    Returns:
        New dict with only allowed fields.
    """
    allowed = allowed_fields or ALLOWED_EXTERNAL_FIELDS
    return {k: v for k, v in data.items() if k in allowed}


def sanitize_for_logging(data: dict[str, Any]) -> dict[str, Any]:
    """Redact PHI values but keep dictionary structure for debugging.

    Useful for log entries where you need to see the structure
    but not the actual PHI values.

    Args:
        data: Dictionary to sanitize for logging.

    Returns:
        Dict with PHI values redacted but keys preserved.
    """
    result: dict[str, Any] = {}
    for key, value in data.items():
        if key in ALLOWED_EXTERNAL_FIELDS:
            result[key] = value
        elif isinstance(value, str):
            if contains_phi(value):
                result[key] = REDACTED
            else:
                result[key] = value
        elif isinstance(value, dict):
            result[key] = sanitize_for_logging(value)
        elif isinstance(value, list):
            result[key] = [
                sanitize_for_logging(item) if isinstance(item, dict)
                else (REDACTED if isinstance(item, str) and contains_phi(item) else item)
                for item in value
            ]
        else:
            result[key] = value
    return result


def sanitize_for_sms(text: str) -> str:
    """Aggressively sanitize text for SMS — strip anything that could be PHI.

    Args:
        text: Text to sanitize.

    Returns:
        Sanitized text safe for SMS.

    Raises:
        ValueError: If the text still contains PHI after redaction.
    """
    redacted = redact_phi(text)
    if REDACTED in redacted:
        raise ValueError(
            "HIPAA VIOLATION: Text contains PHI that cannot be sent via SMS. "
            "Use HIPAA-safe templates from sms.templates instead."
        )
    return text
