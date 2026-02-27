#!/usr/bin/env python3
"""Test the scheduling backend independently."""

import asyncio
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scheduling.factory import create_scheduling_backend
from scheduling.models import PatientInfo, TimeSlot


async def main():
    """Run scheduling backend tests."""
    print("\n=== Scheduling Backend Test ===\n")

    backend_name = os.getenv("SCHEDULING_BACKEND", "local_calendar")
    print(f"Backend: {backend_name}")

    backend = create_scheduling_backend()
    await backend.initialize()

    # Test 1: Get available slots
    print("\n1. Getting available slots for next 3 days...")
    tomorrow = date.today() + timedelta(days=1)
    end_date = tomorrow + timedelta(days=3)
    slots = await backend.get_available_slots(tomorrow, end_date, "cleaning")
    print(f"   Found {len(slots)} available cleaning slots")
    for slot in slots[:5]:
        print(f"   - {slot.formatted_date()} at {slot.formatted_time()} with {slot.provider_name}")

    # Test 2: Get next available
    print("\n2. Getting next available slot for an exam...")
    next_slot = await backend.get_next_available("exam")
    if next_slot:
        print(f"   Next exam: {next_slot.formatted_date()} at {next_slot.formatted_time()}")
    else:
        print("   No slots available")

    # Test 3: Book and cancel
    if slots:
        print("\n3. Testing book and cancel...")
        test_slot = slots[0]
        patient = PatientInfo(
            name="Test Patient",
            phone="+15550000000",
            is_new_patient=True,
        )
        apt = await backend.book_appointment(test_slot, patient, "cleaning", "Test booking")
        print(f"   Booked: {apt.id}")

        cancelled = await backend.cancel_appointment(apt.id)
        print(f"   Cancelled: {cancelled}")

    # Test 4: Get appointments
    print("\n4. Getting today's appointments...")
    today = date.today()
    apts = await backend.get_appointments(today, today + timedelta(days=7))
    print(f"   Found {len(apts)} appointments")

    await backend.close()
    print("\n=== Scheduling Test Complete ===\n")


if __name__ == "__main__":
    asyncio.run(main())
