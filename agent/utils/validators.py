"""Input validation utilities for phone numbers, dates, names, and more."""

import re
from datetime import date, datetime, timedelta

# Valid procedure types
VALID_PROCEDURES: set[str] = {
    "cleaning",
    "exam",
    "emergency",
    "filling",
    "crown",
    "root_canal",
    "extraction",
    "whitening",
    "consultation",
    "other",
}

# Natural language to procedure type mapping
PROCEDURE_ALIASES: dict[str, str] = {
    "cleaning": "cleaning",
    "clean": "cleaning",
    "teeth cleaning": "cleaning",
    "dental cleaning": "cleaning",
    "hygiene": "cleaning",
    "prophylaxis": "cleaning",
    "prophy": "cleaning",
    "exam": "exam",
    "checkup": "exam",
    "check up": "exam",
    "check-up": "exam",
    "examination": "exam",
    "routine exam": "exam",
    "annual exam": "exam",
    "emergency": "emergency",
    "urgent": "emergency",
    "tooth hurts": "emergency",
    "toothache": "emergency",
    "my tooth hurts": "emergency",
    "pain": "emergency",
    "broken tooth": "emergency",
    "chipped tooth": "emergency",
    "knocked out tooth": "emergency",
    "abscess": "emergency",
    "swelling": "emergency",
    "filling": "filling",
    "cavity": "filling",
    "composite": "filling",
    "amalgam": "filling",
    "crown": "crown",
    "cap": "crown",
    "dental crown": "crown",
    "root canal": "root_canal",
    "root-canal": "root_canal",
    "rootcanal": "root_canal",
    "endo": "root_canal",
    "extraction": "extraction",
    "pull tooth": "extraction",
    "tooth removal": "extraction",
    "remove tooth": "extraction",
    "wisdom tooth": "extraction",
    "wisdom teeth": "extraction",
    "whitening": "whitening",
    "bleaching": "whitening",
    "teeth whitening": "whitening",
    "consultation": "consultation",
    "consult": "consultation",
    "second opinion": "consultation",
    "new patient": "consultation",
}

# Time preference mapping
TIME_ALIASES: dict[str, str] = {
    "morning": "morning",
    "am": "morning",
    "early": "morning",
    "first thing": "morning",
    "before lunch": "morning",
    "afternoon": "afternoon",
    "pm": "afternoon",
    "after lunch": "afternoon",
    "later": "afternoon",
    "late": "afternoon",
    "evening": "afternoon",
    "any": "any",
    "anytime": "any",
    "whenever": "any",
    "flexible": "any",
    "doesn't matter": "any",
    "don't care": "any",
    "no preference": "any",
}

# Day name mapping for relative date parsing
DAY_NAMES: dict[str, int] = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def validate_phone(phone: str) -> str:
    """Validate and normalize a US phone number to E.164 format.

    Accepts: (555) 123-4567, 555-123-4567, 5551234567, +15551234567, etc.

    Args:
        phone: Phone number in any common US format.

    Returns:
        E.164 formatted number: +1XXXXXXXXXX

    Raises:
        ValueError: If the number is invalid.
    """
    digits = re.sub(r"[^\d]", "", phone)

    if digits.startswith("1") and len(digits) == 11:
        return f"+{digits}"
    elif len(digits) == 10:
        return f"+1{digits}"
    elif len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    else:
        raise ValueError(
            f"Invalid US phone number: '{phone}'. "
            "Expected 10 digits or 11 digits starting with 1."
        )


def validate_date(date_str: str) -> date:
    """Parse various date formats into a date object.

    Supports:
        - ISO format: YYYY-MM-DD
        - US format: MM/DD/YYYY, MM-DD-YYYY
        - Relative: "today", "tomorrow", "next Monday", etc.

    Args:
        date_str: Date string in any supported format.

    Returns:
        Parsed date object.

    Raises:
        ValueError: If the date format is not recognized.
    """
    cleaned = date_str.strip().lower()
    today = date.today()

    # Relative dates
    if cleaned == "today":
        return today
    elif cleaned == "tomorrow":
        return today + timedelta(days=1)
    elif cleaned == "day after tomorrow":
        return today + timedelta(days=2)

    # "next [day]"
    next_match = re.match(r"next\s+(\w+)", cleaned)
    if next_match:
        day_name = next_match.group(1)
        if day_name in DAY_NAMES:
            target_dow = DAY_NAMES[day_name]
            days_ahead = target_dow - today.weekday()
            if days_ahead <= 0:
                days_ahead += 7
            return today + timedelta(days=days_ahead)

    # "this [day]"
    this_match = re.match(r"this\s+(\w+)", cleaned)
    if this_match:
        day_name = this_match.group(1)
        if day_name in DAY_NAMES:
            target_dow = DAY_NAMES[day_name]
            days_ahead = target_dow - today.weekday()
            if days_ahead <= 0:
                days_ahead += 7
            return today + timedelta(days=days_ahead)

    # Try standard formats
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue

    raise ValueError(
        f"Could not parse date: '{date_str}'. "
        "Try formats like '2025-03-15', '03/15/2025', 'tomorrow', or 'next Monday'."
    )


def validate_name(name: str) -> str:
    """Validate and normalize a person's name.

    Args:
        name: Name input from caller.

    Returns:
        Cleaned and title-cased name.

    Raises:
        ValueError: If name is clearly invalid.
    """
    cleaned = name.strip()

    if not cleaned:
        raise ValueError("Name cannot be empty.")

    if len(cleaned) < 2:
        raise ValueError("Name is too short.")

    if re.match(r"^\d+$", cleaned):
        raise ValueError("Name cannot be all numbers.")

    # Remove extra whitespace
    cleaned = re.sub(r"\s+", " ", cleaned)

    # Title case
    return cleaned.title()


def validate_procedure_type(procedure: str) -> str:
    """Map natural language procedure descriptions to standard types.

    Args:
        procedure: Natural language description of the dental procedure.

    Returns:
        One of the standard procedure types.
    """
    cleaned = procedure.strip().lower()

    # Direct match
    if cleaned in VALID_PROCEDURES:
        return cleaned

    # Alias match
    if cleaned in PROCEDURE_ALIASES:
        return PROCEDURE_ALIASES[cleaned]

    # Fuzzy match — check if any alias is contained in the input
    for alias, proc_type in PROCEDURE_ALIASES.items():
        if alias in cleaned:
            return proc_type

    return "other"


def validate_time_preference(preference: str) -> str:
    """Map natural language time preferences to standard categories.

    Args:
        preference: Natural language time preference.

    Returns:
        One of: "morning", "afternoon", "any".
    """
    cleaned = preference.strip().lower()

    if cleaned in TIME_ALIASES:
        return TIME_ALIASES[cleaned]

    # Check for containment
    for alias, pref in TIME_ALIASES.items():
        if alias in cleaned:
            return pref

    return "any"
