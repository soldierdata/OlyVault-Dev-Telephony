"""Unit tests for the conversation state machine."""

import pytest
import pytest_asyncio

from agent.conversation import (
    ConversationContext,
    ConversationManager,
    ConversationState,
)


@pytest.fixture
def conversation():
    """Create a fresh conversation manager."""
    return ConversationManager(call_id="test-001", caller_number="+15551234567")


class TestConversationStates:
    """Test conversation state transitions."""

    def test_initial_state(self, conversation):
        """Conversation starts in GREETING state."""
        assert conversation.state == ConversationState.GREETING

    @pytest.mark.asyncio
    async def test_greeting_to_identify(self, conversation):
        """Can transition from GREETING to IDENTIFY_REASON."""
        await conversation.transition(
            ConversationState.IDENTIFY_REASON,
            trigger="greeting_complete",
        )
        assert conversation.state == ConversationState.IDENTIFY_REASON

    @pytest.mark.asyncio
    async def test_appointment_flow(self, conversation):
        """Test the full appointment booking flow."""
        states = [
            (ConversationState.IDENTIFY_REASON, "greeting"),
            (ConversationState.COLLECT_PATIENT_INFO, "wants_appointment"),
            (ConversationState.CHECK_AVAILABILITY, "info_collected"),
            (ConversationState.OFFER_SLOTS, "slots_found"),
            (ConversationState.CONFIRM_BOOKING, "slot_selected"),
            (ConversationState.SEND_CONFIRMATION, "confirmed"),
            (ConversationState.FAREWELL, "sms_sent"),
        ]
        for state, trigger in states:
            await conversation.transition(state, trigger=trigger)
            assert conversation.state == state

    @pytest.mark.asyncio
    async def test_emergency_flow(self, conversation):
        """Test the emergency escalation flow."""
        await conversation.transition(ConversationState.IDENTIFY_REASON, trigger="greeting")
        await conversation.transition(ConversationState.ASSESS_SEVERITY, trigger="emergency")
        await conversation.transition(
            ConversationState.SCHEDULE_URGENT_CALLBACK, trigger="urgent"
        )
        await conversation.transition(ConversationState.FAREWELL, trigger="callback_set")
        assert conversation.state == ConversationState.FAREWELL

    @pytest.mark.asyncio
    async def test_human_request_flow(self, conversation):
        """Test the human callback request flow."""
        await conversation.transition(ConversationState.IDENTIFY_REASON, trigger="greeting")
        await conversation.transition(
            ConversationState.COLLECT_CALLBACK_INFO, trigger="wants_human"
        )
        await conversation.transition(ConversationState.LOG_FOR_STAFF, trigger="info_collected")
        await conversation.transition(ConversationState.FAREWELL, trigger="logged")
        assert conversation.state == ConversationState.FAREWELL

    @pytest.mark.asyncio
    async def test_general_question_flow(self, conversation):
        """Test the general question answering flow."""
        await conversation.transition(ConversationState.IDENTIFY_REASON, trigger="greeting")
        await conversation.transition(ConversationState.ANSWER_FROM_KB, trigger="question")
        await conversation.transition(
            ConversationState.ASK_IF_ANYTHING_ELSE, trigger="answered"
        )
        await conversation.transition(ConversationState.FAREWELL, trigger="no_more")
        assert conversation.state == ConversationState.FAREWELL

    @pytest.mark.asyncio
    async def test_state_history_logged(self, conversation):
        """State transitions are recorded in history."""
        await conversation.transition(ConversationState.IDENTIFY_REASON, trigger="greeting")
        await conversation.transition(ConversationState.ANSWER_FROM_KB, trigger="question")

        assert len(conversation.context.state_history) == 2
        assert conversation.context.state_history[0]["to"] == "identify_reason"
        assert conversation.context.state_history[1]["to"] == "answer_from_kb"

    def test_turn_counter(self, conversation):
        """Turn counter increments correctly."""
        assert conversation.context.turn_count == 0
        conversation.increment_turn()
        assert conversation.context.turn_count == 1
        conversation.increment_turn()
        assert conversation.context.turn_count == 2

    def test_get_outcome_booked(self, conversation):
        """Outcome is 'booked' when appointment ID is set."""
        conversation.context.appointment_id = "apt-123"
        assert conversation.get_outcome() == "booked"

    def test_get_outcome_escalated(self, conversation):
        """Outcome is 'escalated' when escalation level is set."""
        conversation.context.escalation_level = "urgent"
        assert conversation.get_outcome() == "escalated"

    def test_get_summary(self, conversation):
        """Summary includes key conversation details."""
        conversation.context.caller_number = "+15551234567"
        conversation.context.call_reason = "appointment"
        conversation.context.patient.name = "Jane Doe"
        summary = conversation.get_summary()
        assert "+15551234567" in summary
        assert "appointment" in summary
        assert "Jane Doe" in summary
