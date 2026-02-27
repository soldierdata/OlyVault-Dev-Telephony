"""Local calendar scheduling backend.

Self-contained database using SQLite or PostgreSQL for dental offices
that don't use Open Dental or NexHealth. Provides full CRUD for
providers, office hours, and appointments.
"""

import logging
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import uuid4

from scheduling.base import SchedulingBackend
from scheduling.models import (
    Appointment,
    AppointmentStatus,
    PatientInfo,
    Provider,
    SlotUnavailableError,
    TimeSlot,
)

logger = logging.getLogger(__name__)

DEFAULT_SLOT_MINUTES = 30

# Day-of-week mapping (0 = Monday, 6 = Sunday)
DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

PROCEDURE_DURATIONS: dict[str, int] = {
    "cleaning": 60,
    "exam": 30,
    "emergency": 30,
    "filling": 60,
    "crown": 90,
    "root_canal": 120,
    "extraction": 60,
    "whitening": 90,
    "consultation": 30,
    "other": 30,
}

# SQL for creating tables (SQLite-compatible)
CREATE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS providers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    title TEXT DEFAULT 'DDS',
    specialties TEXT DEFAULT '[]',
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS operatories (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    provider_id TEXT,
    FOREIGN KEY (provider_id) REFERENCES providers(id)
);

CREATE TABLE IF NOT EXISTS office_hours (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_id TEXT NOT NULL,
    day_of_week INTEGER NOT NULL,
    open_time TEXT NOT NULL,
    close_time TEXT NOT NULL,
    FOREIGN KEY (provider_id) REFERENCES providers(id)
);

CREATE TABLE IF NOT EXISTS blocked_times (
    id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    reason TEXT DEFAULT '',
    FOREIGN KEY (provider_id) REFERENCES providers(id)
);

CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    provider_id TEXT NOT NULL,
    patient_name TEXT NOT NULL,
    patient_phone TEXT NOT NULL,
    patient_is_new INTEGER DEFAULT 0,
    procedure_type TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    status TEXT DEFAULT 'scheduled',
    notes TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (provider_id) REFERENCES providers(id)
);

CREATE INDEX IF NOT EXISTS idx_appointments_time_status
    ON appointments(start_time, status);
CREATE INDEX IF NOT EXISTS idx_appointments_provider_time
    ON appointments(provider_id, start_time);
"""


class LocalCalendarBackend(SchedulingBackend):
    """Self-contained scheduling backend using SQLite or PostgreSQL.

    Provides full appointment management without external dependencies.
    Staff can manage providers, hours, and blocked times via the dashboard.
    """

    def __init__(
        self,
        db_type: str = "sqlite",
        db_path: str = "./data/calendar.db",
        db_url: str | None = None,
    ) -> None:
        self.db_type = db_type
        self.db_path = db_path
        self.db_url = db_url
        self._conn = None

    async def initialize(self) -> None:
        """Set up the database connection and create tables if needed."""
        if self.db_type == "sqlite":
            import aiosqlite

            # Ensure directory exists
            db_dir = os.path.dirname(os.path.abspath(self.db_path))
            Path(db_dir).mkdir(parents=True, exist_ok=True)

            self._conn = await aiosqlite.connect(self.db_path)
            self._conn.row_factory = aiosqlite.Row
            await self._conn.executescript(CREATE_TABLES_SQL)
            await self._conn.commit()
            logger.info("SQLite calendar database initialized at %s", self.db_path)
        else:
            import asyncpg

            self._conn = await asyncpg.connect(self.db_url)
            # PostgreSQL table creation handled by db/init.sql or migrations
            logger.info("PostgreSQL calendar database connected")

    async def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            await self._conn.close()
            logger.info("Calendar database connection closed")

    async def _execute(self, query: str, params: tuple = ()) -> list[dict]:
        """Execute a query and return results as list of dicts."""
        if self.db_type == "sqlite":
            cursor = await self._conn.execute(query, params)
            rows = await cursor.fetchall()
            if rows:
                cols = [desc[0] for desc in cursor.description]
                return [dict(zip(cols, row)) for row in rows]
            return []
        else:
            rows = await self._conn.fetch(query, *params)
            return [dict(row) for row in rows]

    async def _execute_one(self, query: str, params: tuple = ()) -> dict | None:
        """Execute a query and return a single result."""
        results = await self._execute(query, params)
        return results[0] if results else None

    async def _write(self, query: str, params: tuple = ()) -> None:
        """Execute a write query."""
        if self.db_type == "sqlite":
            await self._conn.execute(query, params)
            await self._conn.commit()
        else:
            await self._conn.execute(query, *params)

    # ── Provider Management ──────────────────────────────────────

    async def add_provider(self, provider: Provider) -> Provider:
        """Add a new provider to the calendar."""
        import json

        await self._write(
            "INSERT INTO providers (id, name, title, specialties, active) "
            "VALUES (?, ?, ?, ?, ?)",
            (provider.id, provider.name, provider.title, json.dumps(provider.specialties), 1),
        )
        logger.info("Added provider: %s (%s)", provider.name, provider.id)
        return provider

    async def get_providers(self) -> list[Provider]:
        """Fetch all active providers."""
        import json

        rows = await self._execute(
            "SELECT id, name, title, specialties FROM providers WHERE active = 1"
        )
        return [
            Provider(
                id=r["id"],
                name=r["name"],
                title=r["title"],
                specialties=json.loads(r.get("specialties", "[]")),
            )
            for r in rows
        ]

    # ── Office Hours Management ──────────────────────────────────

    async def update_office_hours(
        self, provider_id: str, day_of_week: int, open_time: str, close_time: str
    ) -> None:
        """Set office hours for a provider on a given day of week.

        Args:
            provider_id: Provider ID.
            day_of_week: 0=Monday through 6=Sunday.
            open_time: Opening time as HH:MM string.
            close_time: Closing time as HH:MM string.
        """
        # Remove existing entry for this provider/day
        await self._write(
            "DELETE FROM office_hours WHERE provider_id = ? AND day_of_week = ?",
            (provider_id, day_of_week),
        )
        if open_time.lower() != "closed":
            await self._write(
                "INSERT INTO office_hours (provider_id, day_of_week, open_time, close_time) "
                "VALUES (?, ?, ?, ?)",
                (provider_id, day_of_week, open_time, close_time),
            )

    async def _get_office_hours(
        self, provider_id: str, day_of_week: int
    ) -> dict | None:
        """Get office hours for a provider on a specific day."""
        return await self._execute_one(
            "SELECT open_time, close_time FROM office_hours "
            "WHERE provider_id = ? AND day_of_week = ?",
            (provider_id, day_of_week),
        )

    # ── Blocked Time Management ──────────────────────────────────

    async def add_blocked_time(
        self,
        provider_id: str,
        start_time: datetime,
        end_time: datetime,
        reason: str = "",
    ) -> str:
        """Block a time range for a provider (holiday, lunch, meeting, etc.)."""
        block_id = str(uuid4())
        await self._write(
            "INSERT INTO blocked_times (id, provider_id, start_time, end_time, reason) "
            "VALUES (?, ?, ?, ?, ?)",
            (block_id, provider_id, start_time.isoformat(), end_time.isoformat(), reason),
        )
        return block_id

    async def _get_blocked_times(
        self, provider_id: str, target_date: date
    ) -> list[dict]:
        """Get blocked times for a provider on a specific date."""
        day_start = datetime.combine(target_date, time.min).isoformat()
        day_end = datetime.combine(target_date, time.max).isoformat()
        return await self._execute(
            "SELECT start_time, end_time FROM blocked_times "
            "WHERE provider_id = ? AND start_time < ? AND end_time > ?",
            (provider_id, day_end, day_start),
        )

    async def _get_existing_appointments(
        self, provider_id: str, target_date: date
    ) -> list[dict]:
        """Get existing appointments for a provider on a specific date."""
        day_start = datetime.combine(target_date, time.min).isoformat()
        day_end = datetime.combine(target_date + timedelta(days=1), time.min).isoformat()
        return await self._execute(
            "SELECT id, start_time, end_time FROM appointments "
            "WHERE provider_id = ? AND start_time >= ? AND start_time < ? "
            "AND status NOT IN ('cancelled')",
            (provider_id, day_start, day_end),
        )

    # ── Core Scheduling Methods ──────────────────────────────────

    async def get_available_slots(
        self,
        start_date: date,
        end_date: date,
        procedure_type: str | None = None,
        provider_id: str | None = None,
    ) -> list[TimeSlot]:
        """Compute available slots from office hours minus appointments and blocks."""
        slot_duration = PROCEDURE_DURATIONS.get(procedure_type or "other", DEFAULT_SLOT_MINUTES)
        providers = await self.get_providers()

        if provider_id:
            providers = [p for p in providers if p.id == provider_id]

        all_slots: list[TimeSlot] = []
        current_date = start_date

        while current_date <= end_date:
            dow = current_date.weekday()

            for provider in providers:
                hours = await self._get_office_hours(provider.id, dow)
                if not hours:
                    continue

                open_h, open_m = map(int, hours["open_time"].split(":"))
                close_h, close_m = map(int, hours["close_time"].split(":"))
                day_start = datetime.combine(current_date, time(open_h, open_m))
                day_end = datetime.combine(current_date, time(close_h, close_m))

                # Skip past dates
                now = datetime.now()
                if day_end <= now:
                    current_date += timedelta(days=1)
                    continue
                if day_start < now:
                    # Round up to next slot boundary
                    minutes_past = (now - day_start).total_seconds() / 60
                    slots_past = int(minutes_past / slot_duration) + 1
                    day_start += timedelta(minutes=slots_past * slot_duration)

                # Get existing appointments and blocked times
                appointments = await self._get_existing_appointments(
                    provider.id, current_date
                )
                blocked = await self._get_blocked_times(provider.id, current_date)

                # Build list of busy intervals
                busy_intervals: list[tuple[datetime, datetime]] = []
                for apt in appointments:
                    busy_intervals.append(
                        (
                            datetime.fromisoformat(apt["start_time"]),
                            datetime.fromisoformat(apt["end_time"]),
                        )
                    )
                for blk in blocked:
                    busy_intervals.append(
                        (
                            datetime.fromisoformat(blk["start_time"]),
                            datetime.fromisoformat(blk["end_time"]),
                        )
                    )
                busy_intervals.sort(key=lambda x: x[0])

                # Generate available slots
                slot_start = day_start
                while slot_start + timedelta(minutes=slot_duration) <= day_end:
                    slot_end = slot_start + timedelta(minutes=slot_duration)

                    # Check if this slot overlaps with any busy interval
                    is_free = True
                    for busy_start, busy_end in busy_intervals:
                        if slot_start < busy_end and slot_end > busy_start:
                            is_free = False
                            # Jump past this busy interval
                            slot_start = busy_end
                            break

                    if is_free:
                        all_slots.append(
                            TimeSlot(
                                id=f"lc_{provider.id}_{slot_start.isoformat()}",
                                provider_id=provider.id,
                                provider_name=provider.name,
                                start_time=slot_start,
                                end_time=slot_end,
                                is_available=True,
                                procedure_types=[procedure_type] if procedure_type else [],
                            )
                        )
                        slot_start += timedelta(minutes=slot_duration)
                    # If not free, slot_start was already advanced past busy interval

            current_date += timedelta(days=1)

        return all_slots

    async def book_appointment(
        self,
        slot: TimeSlot,
        patient: PatientInfo,
        procedure_type: str,
        notes: str = "",
    ) -> Appointment:
        """Book an appointment, checking for conflicts first."""
        # Check for conflicts
        conflicts = await self._execute(
            "SELECT id FROM appointments "
            "WHERE provider_id = ? AND status != 'cancelled' "
            "AND start_time < ? AND end_time > ?",
            (slot.provider_id, slot.end_time.isoformat(), slot.start_time.isoformat()),
        )
        if conflicts:
            raise SlotUnavailableError(
                slot.id, "Time slot conflicts with an existing appointment"
            )

        apt_id = str(uuid4())
        now = datetime.now().isoformat()

        await self._write(
            "INSERT INTO appointments "
            "(id, provider_id, patient_name, patient_phone, patient_is_new, "
            "procedure_type, start_time, end_time, status, notes, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                apt_id,
                slot.provider_id,
                patient.name,
                patient.phone,
                1 if patient.is_new_patient else 0,
                procedure_type,
                slot.start_time.isoformat(),
                slot.end_time.isoformat(),
                AppointmentStatus.SCHEDULED,
                notes,
                now,
                now,
            ),
        )

        logger.info(
            "Booked appointment %s for %s at %s with %s",
            apt_id,
            patient.name,
            slot.start_time,
            slot.provider_name,
        )

        return Appointment(
            id=apt_id,
            slot=slot,
            patient=patient,
            procedure_type=procedure_type,
            status=AppointmentStatus.SCHEDULED,
            notes=notes,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

    async def cancel_appointment(self, appointment_id: str) -> bool:
        """Cancel an existing appointment."""
        now = datetime.now().isoformat()
        await self._write(
            "UPDATE appointments SET status = ?, updated_at = ? WHERE id = ?",
            (AppointmentStatus.CANCELLED, now, appointment_id),
        )
        logger.info("Cancelled appointment %s", appointment_id)
        return True

    async def get_next_available(
        self,
        procedure_type: str,
        after: datetime | None = None,
    ) -> TimeSlot | None:
        """Find the next available slot by iterating forward through days."""
        start = after or datetime.now()
        search_date = start.date()
        if start.date() == date.today():
            search_date = date.today()
        else:
            search_date = start.date()

        # Search up to 30 days out
        for day_offset in range(30):
            target = search_date + timedelta(days=day_offset)
            slots = await self.get_available_slots(
                target, target, procedure_type
            )
            # Filter slots that are after the 'after' datetime
            valid_slots = [
                s for s in slots if s.start_time > start
            ]
            if valid_slots:
                return valid_slots[0]

        return None

    async def get_appointments(
        self, date_from: date, date_to: date
    ) -> list[Appointment]:
        """Get all appointments in a date range."""
        rows = await self._execute(
            "SELECT * FROM appointments "
            "WHERE start_time >= ? AND start_time < ? "
            "ORDER BY start_time",
            (
                datetime.combine(date_from, time.min).isoformat(),
                datetime.combine(date_to + timedelta(days=1), time.min).isoformat(),
            ),
        )

        appointments: list[Appointment] = []
        for row in rows:
            slot = TimeSlot(
                id=row["id"],
                provider_id=row["provider_id"],
                provider_name="",  # Would need a join
                start_time=datetime.fromisoformat(row["start_time"]),
                end_time=datetime.fromisoformat(row["end_time"]),
            )
            # Look up provider name
            prov = await self._execute_one(
                "SELECT name FROM providers WHERE id = ?", (row["provider_id"],)
            )
            if prov:
                slot.provider_name = prov["name"]

            appointments.append(
                Appointment(
                    id=row["id"],
                    slot=slot,
                    patient=PatientInfo(
                        name=row["patient_name"],
                        phone=row["patient_phone"],
                        is_new_patient=bool(row.get("patient_is_new", 0)),
                    ),
                    procedure_type=row["procedure_type"],
                    status=row["status"],
                    notes=row.get("notes", ""),
                    created_at=datetime.fromisoformat(row["created_at"]),
                    updated_at=datetime.fromisoformat(row["updated_at"]),
                )
            )

        return appointments
