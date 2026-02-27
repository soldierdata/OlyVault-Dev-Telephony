#!/usr/bin/env python3
"""Populate the local calendar with sample data for testing.

Creates providers, office hours, and a realistic set of existing
appointments so the demo schedule looks populated.
"""

import asyncio
import os
import sys
from datetime import date, datetime, time, timedelta
from uuid import uuid4

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scheduling.local_calendar import LocalCalendarBackend
from scheduling.models import PatientInfo, Provider


async def seed() -> None:
    """Seed the local calendar database with demo data."""
    db_path = os.getenv("LOCAL_DB_PATH", "./data/calendar.db")
    backend = LocalCalendarBackend(db_type="sqlite", db_path=db_path)
    await backend.initialize()

    print("Seeding demo schedule data...\n")

    # Create providers
    providers = [
        Provider(id="prov_smith", name="Dr. Smith", title="DDS", specialties=["general", "cosmetic"]),
        Provider(id="prov_jones", name="Dr. Jones", title="DDS", specialties=["general", "pediatric"]),
        Provider(id="prov_sarah", name="Sarah", title="RDH", specialties=["cleanings"]),
        Provider(id="prov_mike", name="Mike", title="RDH", specialties=["cleanings"]),
    ]

    for prov in providers:
        try:
            await backend.add_provider(prov)
            print(f"  Added provider: {prov.name} ({prov.title})")
        except Exception:
            print(f"  Provider {prov.name} already exists")

    # Set office hours
    for prov in providers:
        for dow in range(5):  # Monday-Friday
            close = "17:00" if dow < 4 else "14:00"
            await backend.update_office_hours(prov.id, dow, "08:00", close)
    print("  Office hours set: Mon-Thu 8:00-17:00, Fri 8:00-14:00\n")

    # Create sample existing appointments
    today = date.today()
    tomorrow = today + timedelta(days=1)

    sample_appointments = [
        # Tomorrow's appointments
        {"provider": "prov_smith", "name": "Alice Johnson", "phone": "+15551001001",
         "procedure": "exam", "hour": 9, "minute": 0},
        {"provider": "prov_smith", "name": "Bob Williams", "phone": "+15551001002",
         "procedure": "filling", "hour": 10, "minute": 0},
        {"provider": "prov_smith", "name": "Carol Davis", "phone": "+15551001003",
         "procedure": "crown", "hour": 14, "minute": 0},
        {"provider": "prov_jones", "name": "David Brown", "phone": "+15551001004",
         "procedure": "exam", "hour": 8, "minute": 30},
        {"provider": "prov_jones", "name": "Emily Wilson", "phone": "+15551001005",
         "procedure": "consultation", "hour": 11, "minute": 0},
        {"provider": "prov_sarah", "name": "Frank Miller", "phone": "+15551001006",
         "procedure": "cleaning", "hour": 8, "minute": 0},
        {"provider": "prov_sarah", "name": "Grace Taylor", "phone": "+15551001007",
         "procedure": "cleaning", "hour": 10, "minute": 0},
        {"provider": "prov_mike", "name": "Henry Anderson", "phone": "+15551001008",
         "procedure": "cleaning", "hour": 9, "minute": 0},
    ]

    # Add appointments for tomorrow and the day after
    for day_offset in [1, 2, 3]:
        target_date = today + timedelta(days=day_offset)
        if target_date.weekday() >= 5:  # Skip weekends
            continue

        for apt in sample_appointments:
            from scheduling.models import TimeSlot

            start = datetime.combine(target_date, time(apt["hour"], apt["minute"]))
            duration_map = {"exam": 30, "cleaning": 60, "filling": 60, "crown": 90, "consultation": 30}
            duration = duration_map.get(apt["procedure"], 30)
            end = start + timedelta(minutes=duration)

            slot = TimeSlot(
                id=f"lc_{apt['provider']}_{start.isoformat()}",
                provider_id=apt["provider"],
                provider_name="",
                start_time=start,
                end_time=end,
            )
            patient = PatientInfo(name=apt["name"], phone=apt["phone"])

            try:
                await backend.book_appointment(slot, patient, apt["procedure"])
                print(f"  Booked: {apt['name']} — {apt['procedure']} on {target_date} at {apt['hour']}:{apt['minute']:02d}")
            except Exception as e:
                print(f"  Skipped: {apt['name']} — {e}")

    # Add a blocked time (lunch break)
    for prov in providers:
        for day_offset in [1, 2, 3]:
            target_date = today + timedelta(days=day_offset)
            if target_date.weekday() >= 5:
                continue
            lunch_start = datetime.combine(target_date, time(12, 0))
            lunch_end = datetime.combine(target_date, time(13, 0))
            await backend.add_blocked_time(prov.id, lunch_start, lunch_end, "Lunch break")

    print("\n  Lunch breaks blocked: 12:00-13:00 for all providers")

    await backend.close()
    print("\n\033[32m✓ Demo schedule seeded successfully!\033[0m")
    print(f"  Database: {db_path}")


if __name__ == "__main__":
    asyncio.run(seed())
