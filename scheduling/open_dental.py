"""Open Dental direct database scheduling backend.

Connects directly to Open Dental's MySQL/MariaDB database to read
provider schedules and manage appointments.
"""

import logging
from datetime import date, datetime, time, timedelta
from uuid import uuid4

from scheduling.base import SchedulingBackend
from scheduling.models import (
    Appointment,
    AppointmentStatus,
    PatientInfo,
    SlotUnavailableError,
    TimeSlot,
)

logger = logging.getLogger(__name__)

# Open Dental appointment status codes
OD_STATUS_SCHEDULED = 1
OD_STATUS_COMPLETE = 2
OD_STATUS_UNSCHEDULED = 3
OD_STATUS_BROKEN = 5

# Default slot duration in minutes
DEFAULT_SLOT_MINUTES = 30

# Procedure type to estimated duration mapping (minutes)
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


class OpenDentalBackend(SchedulingBackend):
    """Scheduling backend that connects to Open Dental's MySQL/MariaDB database.

    Reads from the appointment, operatory, provider, and schedule tables.
    Writes new appointments following Open Dental's schema conventions.
    """

    def __init__(
        self,
        host: str,
        port: int,
        user: str,
        password: str,
        db_name: str,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.db_name = db_name
        self._pool = None

    async def initialize(self) -> None:
        """Create the MySQL connection pool."""
        try:
            import aiomysql

            self._pool = await aiomysql.create_pool(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                db=self.db_name,
                minsize=2,
                maxsize=10,
                autocommit=True,
            )
            logger.info("Connected to Open Dental database at %s:%d", self.host, self.port)
        except Exception as e:
            logger.error("Failed to connect to Open Dental DB: %s", e)
            raise

    async def close(self) -> None:
        """Close the connection pool."""
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            logger.info("Open Dental database connection closed")

    async def _get_providers(self) -> list[dict]:
        """Fetch active providers from Open Dental."""
        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT ProvNum, Abbr, LName, FName, IsHidden "
                    "FROM provider WHERE IsHidden = 0"
                )
                return await cur.fetchall()

    async def _get_existing_appointments(
        self, start_date: date, end_date: date, provider_num: int | None = None
    ) -> list[dict]:
        """Fetch existing appointments for a date range."""
        import aiomysql

        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                query = (
                    "SELECT AptNum, PatNum, ProvNum, AptDateTime, Pattern, AptStatus, Note "
                    "FROM appointment "
                    "WHERE AptDateTime >= %s AND AptDateTime < %s "
                    "AND AptStatus IN (%s, %s)"
                )
                params: list = [
                    datetime.combine(start_date, time.min),
                    datetime.combine(end_date + timedelta(days=1), time.min),
                    OD_STATUS_SCHEDULED,
                    OD_STATUS_COMPLETE,
                ]
                if provider_num:
                    query += " AND ProvNum = %s"
                    params.append(provider_num)
                await cur.execute(query, params)
                return await cur.fetchall()

    async def _get_schedule_for_day(
        self, target_date: date, provider_num: int | None = None
    ) -> list[dict]:
        """Fetch provider schedules for a specific day."""
        import aiomysql

        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                query = (
                    "SELECT ScheduleNum, ProvNum, SchedDate, StartTime, StopTime, SchedType "
                    "FROM schedule "
                    "WHERE SchedDate = %s AND SchedType = 0"  # 0 = Practice schedule
                )
                params: list = [target_date]
                if provider_num:
                    query += " AND ProvNum = %s"
                    params.append(provider_num)
                await cur.execute(query, params)
                return await cur.fetchall()

    def _find_gaps(
        self,
        schedule_start: datetime,
        schedule_end: datetime,
        appointments: list[dict],
        slot_minutes: int = DEFAULT_SLOT_MINUTES,
    ) -> list[tuple[datetime, datetime]]:
        """Find available gaps between existing appointments."""
        # Sort appointments by start time
        sorted_apts = sorted(appointments, key=lambda a: a["AptDateTime"])
        gaps: list[tuple[datetime, datetime]] = []
        current = schedule_start

        for apt in sorted_apts:
            apt_start = apt["AptDateTime"]
            # Pattern field: each character = 5 minutes (X=provider, /)
            pattern_len = len(apt.get("Pattern", "")) or 6  # default 30 min
            apt_duration = timedelta(minutes=pattern_len * 5)
            apt_end = apt_start + apt_duration

            if current + timedelta(minutes=slot_minutes) <= apt_start:
                gaps.append((current, apt_start))
            current = max(current, apt_end)

        if current + timedelta(minutes=slot_minutes) <= schedule_end:
            gaps.append((current, schedule_end))

        return gaps

    async def get_available_slots(
        self,
        start_date: date,
        end_date: date,
        procedure_type: str | None = None,
        provider_id: str | None = None,
    ) -> list[TimeSlot]:
        """Query Open Dental for available appointment slots."""
        slot_duration = PROCEDURE_DURATIONS.get(procedure_type or "other", DEFAULT_SLOT_MINUTES)
        provider_num = int(provider_id) if provider_id else None
        providers = await self._get_providers()
        slots: list[TimeSlot] = []

        current_date = start_date
        while current_date <= end_date:
            schedules = await self._get_schedule_for_day(current_date, provider_num)
            appointments = await self._get_existing_appointments(
                current_date, current_date, provider_num
            )

            for sched in schedules:
                prov_num = sched["ProvNum"]
                prov = next((p for p in providers if p["ProvNum"] == prov_num), None)
                if not prov:
                    continue

                sched_start = datetime.combine(current_date, sched["StartTime"])
                sched_end = datetime.combine(current_date, sched["StopTime"])

                prov_apts = [a for a in appointments if a["ProvNum"] == prov_num]
                gaps = self._find_gaps(sched_start, sched_end, prov_apts, slot_duration)

                for gap_start, gap_end in gaps:
                    current_slot = gap_start
                    while current_slot + timedelta(minutes=slot_duration) <= gap_end:
                        slots.append(
                            TimeSlot(
                                id=f"od_{prov_num}_{current_slot.isoformat()}",
                                provider_id=str(prov_num),
                                provider_name=f"{prov['FName']} {prov['LName']}",
                                start_time=current_slot,
                                end_time=current_slot + timedelta(minutes=slot_duration),
                                is_available=True,
                            )
                        )
                        current_slot += timedelta(minutes=slot_duration)

            current_date += timedelta(days=1)

        return slots

    async def book_appointment(
        self,
        slot: TimeSlot,
        patient: PatientInfo,
        procedure_type: str,
        notes: str = "",
    ) -> Appointment:
        """Insert a new appointment into Open Dental."""
        import aiomysql

        duration = PROCEDURE_DURATIONS.get(procedure_type, DEFAULT_SLOT_MINUTES)
        pattern = "X" * (duration // 5)  # Open Dental pattern format

        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                # Check for conflicts
                await cur.execute(
                    "SELECT COUNT(*) as cnt FROM appointment "
                    "WHERE ProvNum = %s AND AptDateTime = %s AND AptStatus = %s",
                    (int(slot.provider_id), slot.start_time, OD_STATUS_SCHEDULED),
                )
                row = await cur.fetchone()
                if row and row["cnt"] > 0:
                    raise SlotUnavailableError(slot.id)

                # Insert appointment
                await cur.execute(
                    "INSERT INTO appointment (ProvNum, AptDateTime, Pattern, AptStatus, Note, IsNewPatient) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        int(slot.provider_id),
                        slot.start_time,
                        pattern,
                        OD_STATUS_SCHEDULED,
                        f"{procedure_type}: {notes}".strip(": "),
                        1 if patient.is_new_patient else 0,
                    ),
                )
                apt_id = cur.lastrowid

        return Appointment(
            id=str(apt_id),
            slot=slot,
            patient=patient,
            procedure_type=procedure_type,
            status=AppointmentStatus.SCHEDULED,
            notes=notes,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

    async def cancel_appointment(self, appointment_id: str) -> bool:
        """Cancel an appointment by setting status to Broken."""
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "UPDATE appointment SET AptStatus = %s WHERE AptNum = %s",
                    (OD_STATUS_BROKEN, int(appointment_id)),
                )
                return cur.rowcount > 0

    async def get_next_available(
        self,
        procedure_type: str,
        after: datetime | None = None,
    ) -> TimeSlot | None:
        """Find the next available slot."""
        start = (after or datetime.now()).date()
        if after and after.date() == start:
            start_date = start
        else:
            start_date = start + timedelta(days=1)

        # Search up to 30 days out
        for day_offset in range(30):
            search_date = start_date + timedelta(days=day_offset)
            slots = await self.get_available_slots(
                search_date, search_date, procedure_type
            )
            if slots:
                return slots[0]
        return None

    async def get_appointments(
        self, date_from: date, date_to: date
    ) -> list[Appointment]:
        """Get booked appointments in a date range."""
        import aiomysql

        async with self._pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT a.AptNum, a.ProvNum, a.AptDateTime, a.Pattern, "
                    "a.AptStatus, a.Note, a.IsNewPatient, "
                    "p.FName, p.LName "
                    "FROM appointment a "
                    "LEFT JOIN provider p ON a.ProvNum = p.ProvNum "
                    "WHERE a.AptDateTime >= %s AND a.AptDateTime < %s "
                    "AND a.AptStatus = %s",
                    (
                        datetime.combine(date_from, time.min),
                        datetime.combine(date_to + timedelta(days=1), time.min),
                        OD_STATUS_SCHEDULED,
                    ),
                )
                rows = await cur.fetchall()

        appointments: list[Appointment] = []
        for row in rows:
            pattern_len = len(row.get("Pattern", "")) or 6
            duration = timedelta(minutes=pattern_len * 5)
            slot = TimeSlot(
                id=f"od_{row['AptNum']}",
                provider_id=str(row["ProvNum"]),
                provider_name=f"{row.get('FName', '')} {row.get('LName', '')}".strip(),
                start_time=row["AptDateTime"],
                end_time=row["AptDateTime"] + duration,
            )
            appointments.append(
                Appointment(
                    id=str(row["AptNum"]),
                    slot=slot,
                    patient=PatientInfo(
                        name="(from Open Dental)",
                        phone="",
                        is_new_patient=bool(row.get("IsNewPatient", 0)),
                    ),
                    procedure_type="other",
                    status=AppointmentStatus.SCHEDULED,
                    notes=row.get("Note", ""),
                    created_at=row["AptDateTime"],
                    updated_at=row["AptDateTime"],
                )
            )
        return appointments
