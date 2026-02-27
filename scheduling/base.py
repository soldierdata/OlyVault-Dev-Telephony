"""Abstract base class for all scheduling backends."""

from abc import ABC, abstractmethod
from datetime import date, datetime

from scheduling.models import Appointment, PatientInfo, TimeSlot


class SchedulingBackend(ABC):
    """Abstract interface for dental scheduling systems.

    All scheduling backends (Open Dental, NexHealth, Local Calendar) must
    implement this interface. The factory pattern in factory.py selects
    the correct implementation based on the SCHEDULING_BACKEND env var.
    """

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the backend (connect to DB, set up client, etc.)."""

    @abstractmethod
    async def close(self) -> None:
        """Clean up resources (close connections, etc.)."""

    @abstractmethod
    async def get_available_slots(
        self,
        start_date: date,
        end_date: date,
        procedure_type: str | None = None,
        provider_id: str | None = None,
    ) -> list[TimeSlot]:
        """Return available appointment slots within the date range.

        Args:
            start_date: Start of the search window.
            end_date: End of the search window (inclusive).
            procedure_type: Optional filter by procedure type.
            provider_id: Optional filter by specific provider.

        Returns:
            List of available TimeSlot objects.
        """

    @abstractmethod
    async def book_appointment(
        self,
        slot: TimeSlot,
        patient: PatientInfo,
        procedure_type: str,
        notes: str = "",
    ) -> Appointment:
        """Book an appointment.

        Args:
            slot: The selected time slot.
            patient: Patient information.
            procedure_type: Type of dental procedure.
            notes: Additional notes from the caller.

        Returns:
            The created Appointment object.

        Raises:
            SlotUnavailableError: If the slot has been taken.
        """

    @abstractmethod
    async def cancel_appointment(self, appointment_id: str) -> bool:
        """Cancel an existing appointment.

        Args:
            appointment_id: The appointment to cancel.

        Returns:
            True if successfully cancelled.
        """

    @abstractmethod
    async def get_next_available(
        self,
        procedure_type: str,
        after: datetime | None = None,
    ) -> TimeSlot | None:
        """Get the next single available slot for a procedure type.

        Args:
            procedure_type: Type of procedure to find a slot for.
            after: Only return slots after this datetime. Defaults to now.

        Returns:
            The next available TimeSlot, or None if nothing found within
            a reasonable window (typically 30 days).
        """

    @abstractmethod
    async def get_appointments(
        self,
        date_from: date,
        date_to: date,
    ) -> list[Appointment]:
        """Retrieve booked appointments in a date range.

        Args:
            date_from: Start date.
            date_to: End date (inclusive).

        Returns:
            List of Appointment objects.
        """
