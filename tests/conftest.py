"""Shared test fixtures for the dental AI agent test suite."""

import asyncio
import os
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set test environment variables
os.environ["SCHEDULING_BACKEND"] = "local_calendar"
os.environ["LOCAL_DB_TYPE"] = "sqlite"
os.environ["LOCAL_DB_PATH"] = ":memory:"
os.environ["PRACTICE_NAME"] = "Test Dental"
os.environ["PRACTICE_ADDRESS"] = "123 Test St"
os.environ["PRACTICE_PHONE"] = "+15550001111"
os.environ["SMS_PROVIDER"] = "telnyx"
os.environ["SMS_API_KEY"] = "test_key"
os.environ["SMS_FROM_NUMBER"] = "+15550001111"


@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def local_calendar():
    """Create an in-memory local calendar backend with seed data."""
    from scheduling.local_calendar import LocalCalendarBackend
    from scheduling.models import Provider

    backend = LocalCalendarBackend(db_type="sqlite", db_path=":memory:")
    await backend.initialize()

    # Add providers
    providers = [
        Provider(id="prov_smith", name="Dr. Smith", title="DDS"),
        Provider(id="prov_sarah", name="Sarah", title="RDH"),
    ]
    for prov in providers:
        await backend.add_provider(prov)

    # Set office hours (Mon-Fri 8:00-17:00)
    for prov in providers:
        for dow in range(5):
            close = "17:00" if dow < 4 else "14:00"
            await backend.update_office_hours(prov.id, dow, "08:00", close)

    yield backend
    await backend.close()


@pytest.fixture
def sample_patient():
    """Create a sample patient for testing."""
    from scheduling.models import PatientInfo

    return PatientInfo(
        name="Jane Doe",
        phone="+15551234567",
        is_new_patient=True,
        notes="Test patient",
    )


@pytest.fixture
def office_config():
    """Create a test office configuration."""
    from agent.config import OfficeConfig

    return OfficeConfig(
        practice_name="Test Dental",
        address="123 Test St, Suite 100",
        phone="+15550001111",
        office_hours={
            "monday": "8:00-17:00",
            "tuesday": "8:00-17:00",
            "wednesday": "8:00-17:00",
            "thursday": "8:00-17:00",
            "friday": "8:00-14:00",
            "saturday": "closed",
            "sunday": "closed",
        },
        providers=["Dr. Smith", "Sarah (Hygienist)"],
        accepted_insurance=["Delta Dental", "Cigna"],
        services_offered=["cleanings", "exams", "fillings"],
        emergency_contact="+15559999999",
    )
