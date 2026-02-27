"""Pydantic data models for the scheduling layer."""

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, Field


class ProcedureType(str, Enum):
    """Supported dental procedure types."""

    CLEANING = "cleaning"
    EXAM = "exam"
    EMERGENCY = "emergency"
    FILLING = "filling"
    CROWN = "crown"
    ROOT_CANAL = "root_canal"
    EXTRACTION = "extraction"
    WHITENING = "whitening"
    CONSULTATION = "consultation"
    OTHER = "other"


class AppointmentStatus(str, Enum):
    """Appointment lifecycle statuses."""

    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class TimeSlot(BaseModel):
    """An available appointment time slot."""

    id: str
    provider_id: str
    provider_name: str
    start_time: datetime
    end_time: datetime
    operatory_id: str | None = None
    is_available: bool = True
    procedure_types: list[str] = Field(default_factory=list)

    @property
    def duration_minutes(self) -> int:
        """Calculate slot duration in minutes."""
        delta = self.end_time - self.start_time
        return int(delta.total_seconds() / 60)

    def formatted_time(self) -> str:
        """Return human-readable time string."""
        return self.start_time.strftime("%I:%M %p")

    def formatted_date(self) -> str:
        """Return human-readable date string."""
        return self.start_time.strftime("%A, %B %d")


class PatientInfo(BaseModel):
    """Patient information collected during a call."""

    name: str
    phone: str
    is_new_patient: bool = False
    date_of_birth: date | None = None
    email: str | None = None
    insurance: str | None = None
    notes: str = ""


class Provider(BaseModel):
    """Dental care provider (dentist, hygienist, etc.)."""

    id: str
    name: str
    title: str = "DDS"
    specialties: list[str] = Field(default_factory=list)
    schedule: dict = Field(default_factory=dict)
    is_active: bool = True


class Appointment(BaseModel):
    """A booked appointment."""

    id: str
    slot: TimeSlot
    patient: PatientInfo
    procedure_type: str
    status: str = AppointmentStatus.SCHEDULED
    notes: str = ""
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class SlotUnavailableError(Exception):
    """Raised when a requested appointment slot is no longer available."""

    def __init__(self, slot_id: str, message: str = "Slot is no longer available"):
        self.slot_id = slot_id
        self.message = message
        super().__init__(self.message)
