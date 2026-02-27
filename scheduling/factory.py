"""Factory for creating scheduling backend instances from config."""

import os

from scheduling.base import SchedulingBackend


def create_scheduling_backend() -> SchedulingBackend:
    """Instantiate the correct scheduling backend based on SCHEDULING_BACKEND env var.

    Returns:
        A SchedulingBackend implementation ready for initialization.

    Raises:
        ValueError: If SCHEDULING_BACKEND is set to an unknown value.
    """
    backend = os.getenv("SCHEDULING_BACKEND", "local_calendar")

    if backend == "open_dental":
        from scheduling.open_dental import OpenDentalBackend

        return OpenDentalBackend(
            host=os.getenv("OD_DB_HOST", "localhost"),
            port=int(os.getenv("OD_DB_PORT", "3306")),
            user=os.getenv("OD_DB_USER", ""),
            password=os.getenv("OD_DB_PASSWORD", ""),
            db_name=os.getenv("OD_DB_NAME", "opendental"),
        )
    elif backend == "nexhealth":
        from scheduling.nexhealth import NexHealthBackend

        return NexHealthBackend(
            api_key=os.getenv("NEXHEALTH_API_KEY", ""),
            subdomain=os.getenv("NEXHEALTH_SUBDOMAIN", ""),
            location_id=os.getenv("NEXHEALTH_LOCATION_ID", ""),
        )
    elif backend == "local_calendar":
        from scheduling.local_calendar import LocalCalendarBackend

        return LocalCalendarBackend(
            db_type=os.getenv("LOCAL_DB_TYPE", "sqlite"),
            db_path=os.getenv("LOCAL_DB_PATH", "./data/calendar.db"),
            db_url=os.getenv("DB_URL"),
        )
    else:
        raise ValueError(
            f"Unknown scheduling backend: '{backend}'. "
            "Must be one of: open_dental, nexhealth, local_calendar"
        )
