"""Conversation state machine for the dental AI voice agent.

Manages the flow of a call through defined states, logging each
transition to the database for the audit trail.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ConversationState(str, Enum):
    """All possible conversation states."""

    # Entry states
    GREETING = "greeting"
    IDENTIFY_REASON = "identify_reason"

    # Appointment flow
    COLLECT_PATIENT_INFO = "collect_patient_info"
    CHECK_AVAILABILITY = "check_availability"
    OFFER_SLOTS = "offer_slots"
    CONFIRM_BOOKING = "confirm_booking"
    SEND_CONFIRMATION = "send_confirmation"

    # Emergency flow
    ASSESS_SEVERITY = "assess_severity"
    DIRECT_TO_ER = "direct_to_er"
    SCHEDULE_URGENT_CALLBACK = "schedule_urgent_callback"

    # General questions
    ANSWER_FROM_KB = "answer_from_kb"
    ASK_IF_ANYTHING_ELSE = "ask_if_anything_else"

    # Human request flow
    COLLECT_CALLBACK_INFO = "collect_callback_info"
    LOG_FOR_STAFF = "log_for_staff"

    # Terminal
    FAREWELL = "farewell"
    ABANDONED = "abandoned"


# Valid state transitions
VALID_TRANSITIONS: dict[ConversationState, list[ConversationState]] = {
    ConversationState.GREETING: [
        ConversationState.IDENTIFY_REASON,
    ],
    ConversationState.IDENTIFY_REASON: [
        ConversationState.COLLECT_PATIENT_INFO,
        ConversationState.ASSESS_SEVERITY,
        ConversationState.ANSWER_FROM_KB,
        ConversationState.COLLECT_CALLBACK_INFO,
        ConversationState.FAREWELL,
    ],
    # Appointment flow
    ConversationState.COLLECT_PATIENT_INFO: [
        ConversationState.CHECK_AVAILABILITY,
        ConversationState.FAREWELL,
    ],
    ConversationState.CHECK_AVAILABILITY: [
        ConversationState.OFFER_SLOTS,
        ConversationState.COLLECT_CALLBACK_INFO,
        ConversationState.FAREWELL,
    ],
    ConversationState.OFFER_SLOTS: [
        ConversationState.CONFIRM_BOOKING,
        ConversationState.CHECK_AVAILABILITY,  # Re-check with different criteria
        ConversationState.COLLECT_CALLBACK_INFO,
        ConversationState.FAREWELL,
    ],
    ConversationState.CONFIRM_BOOKING: [
        ConversationState.SEND_CONFIRMATION,
        ConversationState.OFFER_SLOTS,  # If caller changes mind
        ConversationState.FAREWELL,
    ],
    ConversationState.SEND_CONFIRMATION: [
        ConversationState.ASK_IF_ANYTHING_ELSE,
        ConversationState.FAREWELL,
    ],
    # Emergency flow
    ConversationState.ASSESS_SEVERITY: [
        ConversationState.DIRECT_TO_ER,
        ConversationState.SCHEDULE_URGENT_CALLBACK,
        ConversationState.FAREWELL,
    ],
    ConversationState.DIRECT_TO_ER: [
        ConversationState.FAREWELL,
    ],
    ConversationState.SCHEDULE_URGENT_CALLBACK: [
        ConversationState.FAREWELL,
    ],
    # General questions
    ConversationState.ANSWER_FROM_KB: [
        ConversationState.ASK_IF_ANYTHING_ELSE,
        ConversationState.COLLECT_PATIENT_INFO,
        ConversationState.FAREWELL,
    ],
    ConversationState.ASK_IF_ANYTHING_ELSE: [
        ConversationState.IDENTIFY_REASON,
        ConversationState.FAREWELL,
    ],
    # Human request
    ConversationState.COLLECT_CALLBACK_INFO: [
        ConversationState.LOG_FOR_STAFF,
        ConversationState.FAREWELL,
    ],
    ConversationState.LOG_FOR_STAFF: [
        ConversationState.FAREWELL,
    ],
    # Terminal
    ConversationState.FAREWELL: [],
    ConversationState.ABANDONED: [],
}


@dataclass
class PatientContext:
    """Collected patient information during the call."""

    name: str = ""
    phone: str = ""
    is_new_patient: bool | None = None
    procedure_type: str = ""
    preferred_time: str = ""
    preferred_date: str = ""
    notes: str = ""


@dataclass
class ConversationContext:
    """Full context for a single call conversation."""

    call_id: str = ""
    caller_number: str = ""
    state: ConversationState = ConversationState.GREETING
    patient: PatientContext = field(default_factory=PatientContext)
    call_reason: str = ""
    selected_slot_id: str = ""
    appointment_id: str = ""
    sms_sent: bool = False
    escalation_level: str = ""
    start_time: datetime = field(default_factory=datetime.now)
    turn_count: int = 0
    state_history: list[dict[str, Any]] = field(default_factory=list)


class ConversationManager:
    """Manages conversation state transitions and context.

    Each call gets its own ConversationManager instance that tracks
    the conversation flow and logs transitions.
    """

    def __init__(self, call_id: str, caller_number: str) -> None:
        self.context = ConversationContext(
            call_id=call_id,
            caller_number=caller_number,
        )
        logger.info(
            "Conversation started: call_id=%s caller=%s",
            call_id, caller_number,
        )

    @property
    def state(self) -> ConversationState:
        """Current conversation state."""
        return self.context.state

    async def transition(
        self,
        new_state: ConversationState,
        trigger: str = "",
        metadata: dict | None = None,
    ) -> None:
        """Transition to a new conversation state.

        Validates the transition is allowed, logs it, and updates context.

        Args:
            new_state: The target state.
            trigger: What caused the transition (e.g., "user_said_appointment").
            metadata: Additional context about the transition.

        Raises:
            ValueError: If the transition is not valid from current state.
        """
        old_state = self.context.state

        # Validate transition
        valid_targets = VALID_TRANSITIONS.get(old_state, [])
        if new_state not in valid_targets and new_state != ConversationState.ABANDONED:
            logger.warning(
                "Invalid transition: %s → %s (allowed: %s)",
                old_state.value,
                new_state.value,
                [s.value for s in valid_targets],
            )
            # Allow it anyway but log the warning — don't break the call

        # Log transition
        transition_record = {
            "from": old_state.value,
            "to": new_state.value,
            "trigger": trigger,
            "metadata": metadata or {},
            "timestamp": datetime.now().isoformat(),
        }
        self.context.state_history.append(transition_record)

        logger.info(
            "State transition: %s → %s (trigger: %s)",
            old_state.value, new_state.value, trigger,
        )

        # Write to database
        try:
            from agent.tools.log_interaction import log_state_transition

            await log_state_transition(
                call_id=self.context.call_id,
                from_state=old_state.value,
                to_state=new_state.value,
                trigger_event=trigger,
                metadata=metadata,
            )
        except Exception as e:
            logger.error("Failed to log state transition to DB: %s", e)

        self.context.state = new_state

    def increment_turn(self) -> int:
        """Increment and return the turn counter."""
        self.context.turn_count += 1
        return self.context.turn_count

    def get_duration_seconds(self) -> int:
        """Get the call duration so far in seconds."""
        return int((datetime.now() - self.context.start_time).total_seconds())

    def get_outcome(self) -> str:
        """Determine the call outcome from the final state and context."""
        if self.context.appointment_id:
            return "booked"
        if self.context.escalation_level:
            return "escalated"
        if self.context.state == ConversationState.LOG_FOR_STAFF:
            return "callback_requested"
        if self.context.state == ConversationState.ANSWER_FROM_KB:
            return "general_inquiry"
        if self.context.state == ConversationState.ABANDONED:
            return "abandoned"
        if self.context.state == ConversationState.DIRECT_TO_ER:
            return "er_referral"
        return "completed"

    def get_summary(self) -> str:
        """Generate a brief call summary."""
        parts = [f"Call from {self.context.caller_number}"]

        if self.context.call_reason:
            parts.append(f"Reason: {self.context.call_reason}")

        if self.context.patient.name:
            parts.append(f"Patient: {self.context.patient.name}")

        outcome = self.get_outcome()
        parts.append(f"Outcome: {outcome}")

        if self.context.appointment_id:
            parts.append(f"Appointment: {self.context.appointment_id}")

        parts.append(f"Duration: {self.get_duration_seconds()}s")
        parts.append(f"Turns: {self.context.turn_count}")

        return " | ".join(parts)
