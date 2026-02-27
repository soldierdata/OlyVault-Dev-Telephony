"""NexHealth REST API scheduling backend.

Integrates with NexHealth's cloud API for availability and appointment
management. Handles rate limiting and pagination.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from scheduling.base import SchedulingBackend
from scheduling.models import (
    Appointment,
    AppointmentStatus,
    PatientInfo,
    SlotUnavailableError,
    TimeSlot,
)

logger = logging.getLogger(__name__)

BASE_URL = "https://nexhealth.com/api/v1"

# Map NexHealth appointment types to our procedure types
NEXHEALTH_TYPE_MAP: dict[str, str] = {
    "cleaning": "cleaning",
    "prophylaxis": "cleaning",
    "hygiene": "cleaning",
    "exam": "exam",
    "periodic exam": "exam",
    "new patient exam": "exam",
    "emergency": "emergency",
    "limited exam": "emergency",
    "filling": "filling",
    "composite": "filling",
    "amalgam": "filling",
    "crown": "crown",
    "crown prep": "crown",
    "root canal": "root_canal",
    "endo": "root_canal",
    "extraction": "extraction",
    "surgical extraction": "extraction",
    "whitening": "whitening",
    "bleaching": "whitening",
    "consultation": "consultation",
    "consult": "consultation",
}

MAX_RETRIES = 3
RETRY_BASE_DELAY = 1.0


class NexHealthBackend(SchedulingBackend):
    """Scheduling backend using NexHealth's REST API.

    API docs: https://docs.nexhealth.com
    """

    def __init__(
        self,
        api_key: str,
        subdomain: str,
        location_id: str,
    ) -> None:
        self.api_key = api_key
        self.subdomain = subdomain
        self.location_id = location_id
        self._client: httpx.AsyncClient | None = None

    async def initialize(self) -> None:
        """Create the HTTP client with auth headers."""
        self._client = httpx.AsyncClient(
            base_url=BASE_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=30.0,
        )
        logger.info("NexHealth client initialized for subdomain=%s", self.subdomain)

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            logger.info("NexHealth client closed")

    async def _request(
        self,
        method: str,
        path: str,
        params: dict | None = None,
        json_body: dict | None = None,
    ) -> dict[str, Any]:
        """Make an API request with retry logic for rate limiting.

        Args:
            method: HTTP method (GET, POST, PATCH, DELETE).
            path: API path (e.g., /availabilities).
            params: Query parameters.
            json_body: JSON request body.

        Returns:
            Parsed JSON response.

        Raises:
            httpx.HTTPStatusError: On non-retryable errors.
        """
        if not self._client:
            raise RuntimeError("NexHealth client not initialized. Call initialize() first.")

        # Always include subdomain and location
        if params is None:
            params = {}
        params.setdefault("subdomain", self.subdomain)
        params.setdefault("location_id", self.location_id)

        for attempt in range(MAX_RETRIES):
            try:
                response = await self._client.request(
                    method, path, params=params, json=json_body
                )
                response.raise_for_status()
                return response.json()
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429:
                    delay = RETRY_BASE_DELAY * (2**attempt)
                    logger.warning(
                        "NexHealth rate limited, retrying in %.1fs (attempt %d/%d)",
                        delay,
                        attempt + 1,
                        MAX_RETRIES,
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error("NexHealth API error: %s", e)
                    raise

        raise httpx.HTTPStatusError(
            "Max retries exceeded for NexHealth API",
            request=httpx.Request(method, path),
            response=httpx.Response(429),
        )

    async def _paginate(
        self, path: str, params: dict | None = None
    ) -> list[dict]:
        """Fetch all pages of a paginated NexHealth response."""
        if params is None:
            params = {}

        all_data: list[dict] = []
        page = 1

        while True:
            params["page"] = page
            params["per_page"] = 100
            result = await self._request("GET", path, params=params)

            data = result.get("data", [])
            if not data:
                break

            all_data.extend(data)

            # Check if more pages exist
            total = result.get("meta", {}).get("total", len(data))
            if len(all_data) >= total:
                break
            page += 1

        return all_data

    def _map_procedure_type(self, nexhealth_type: str) -> str:
        """Map a NexHealth appointment type to our procedure type enum."""
        lower = nexhealth_type.lower().strip()
        return NEXHEALTH_TYPE_MAP.get(lower, "other")

    async def get_available_slots(
        self,
        start_date: date,
        end_date: date,
        procedure_type: str | None = None,
        provider_id: str | None = None,
    ) -> list[TimeSlot]:
        """Query NexHealth for available appointment slots."""
        params: dict[str, Any] = {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }
        if provider_id:
            params["provider_id"] = provider_id

        data = await self._paginate("/availabilities", params)

        slots: list[TimeSlot] = []
        for entry in data:
            slot_procedure = self._map_procedure_type(
                entry.get("operatory_type", "other")
            )
            if procedure_type and slot_procedure != procedure_type:
                continue

            for slot_data in entry.get("slots", [entry]):
                start_str = slot_data.get("time") or slot_data.get("start_time", "")
                if not start_str:
                    continue
                start_time = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
                duration = slot_data.get("duration", 30)
                end_time = start_time + timedelta(minutes=duration)

                slots.append(
                    TimeSlot(
                        id=str(slot_data.get("id", f"nh_{start_str}")),
                        provider_id=str(slot_data.get("provider_id", "")),
                        provider_name=slot_data.get("provider_name", ""),
                        start_time=start_time,
                        end_time=end_time,
                        operatory_id=str(slot_data.get("operatory_id", "")),
                        is_available=True,
                        procedure_types=[slot_procedure],
                    )
                )

        return slots

    async def book_appointment(
        self,
        slot: TimeSlot,
        patient: PatientInfo,
        procedure_type: str,
        notes: str = "",
    ) -> Appointment:
        """Book an appointment via NexHealth API."""
        body = {
            "appointment": {
                "start_time": slot.start_time.isoformat(),
                "provider_id": int(slot.provider_id) if slot.provider_id.isdigit() else slot.provider_id,
                "operatory_id": slot.operatory_id,
                "note": notes,
                "patient": {
                    "first_name": patient.name.split()[0] if patient.name else "",
                    "last_name": " ".join(patient.name.split()[1:]) if len(patient.name.split()) > 1 else "",
                    "phone": patient.phone,
                    "email": patient.email or "",
                    "bio": {"new_patient": patient.is_new_patient},
                },
            }
        }

        try:
            result = await self._request("POST", "/appointments", json_body=body)
            apt_data = result.get("data", {})
        except httpx.HTTPStatusError as e:
            if e.response.status_code in (409, 422):
                raise SlotUnavailableError(slot.id, "Slot conflict in NexHealth")
            raise

        return Appointment(
            id=str(apt_data.get("id", slot.id)),
            slot=slot,
            patient=patient,
            procedure_type=procedure_type,
            status=AppointmentStatus.SCHEDULED,
            notes=notes,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )

    async def cancel_appointment(self, appointment_id: str) -> bool:
        """Cancel an appointment via NexHealth API."""
        try:
            await self._request(
                "PATCH",
                f"/appointments/{appointment_id}",
                json_body={"appointment": {"status": "cancelled"}},
            )
            return True
        except httpx.HTTPStatusError:
            logger.error("Failed to cancel NexHealth appointment %s", appointment_id)
            return False

    async def get_next_available(
        self,
        procedure_type: str,
        after: datetime | None = None,
    ) -> TimeSlot | None:
        """Find the next available slot via NexHealth."""
        start = (after or datetime.now()).date()
        if start <= date.today():
            start = date.today() + timedelta(days=1)

        slots = await self.get_available_slots(
            start, start + timedelta(days=30), procedure_type
        )
        if slots:
            # Sort by start time and return earliest
            slots.sort(key=lambda s: s.start_time)
            return slots[0]
        return None

    async def get_appointments(
        self, date_from: date, date_to: date
    ) -> list[Appointment]:
        """Fetch appointments from NexHealth."""
        params = {
            "start_date": date_from.isoformat(),
            "end_date": date_to.isoformat(),
        }

        data = await self._paginate("/appointments", params)

        appointments: list[Appointment] = []
        for apt in data:
            start_str = apt.get("start_time", "")
            if not start_str:
                continue
            start_time = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            duration = apt.get("duration", 30)
            end_time = start_time + timedelta(minutes=duration)

            patient_data = apt.get("patient", {})
            patient_name = f"{patient_data.get('first_name', '')} {patient_data.get('last_name', '')}".strip()

            slot = TimeSlot(
                id=str(apt.get("id", "")),
                provider_id=str(apt.get("provider_id", "")),
                provider_name=apt.get("provider_name", ""),
                start_time=start_time,
                end_time=end_time,
            )
            appointments.append(
                Appointment(
                    id=str(apt.get("id", "")),
                    slot=slot,
                    patient=PatientInfo(
                        name=patient_name or "(unknown)",
                        phone=patient_data.get("phone", ""),
                    ),
                    procedure_type=self._map_procedure_type(apt.get("type", "other")),
                    status=apt.get("status", AppointmentStatus.SCHEDULED),
                    notes=apt.get("note", ""),
                    created_at=start_time,
                    updated_at=start_time,
                )
            )

        return appointments
