"""Tool: Log call interaction to the local database."""

import logging
import os
from datetime import datetime
from uuid import uuid4

import asyncpg

logger = logging.getLogger(__name__)


async def log_interaction_tool(
    caller_number: str,
    call_reason: str,
    outcome: str,
    summary: str,
    duration_seconds: int | None = None,
    appointment_id: str | None = None,
    sms_sent: bool = False,
    escalation_level: str | None = None,
    transcript: str | None = None,
    db_url: str | None = None,
) -> dict:
    """Write a call summary to the local database.

    Called at the end of every conversation to create the call log
    entry for the audit trail.

    Args:
        caller_number: Caller's phone number.
        call_reason: Identified reason for the call.
        outcome: Call outcome (booked, voicemail, escalated, etc.).
        summary: Brief summary of the conversation.
        duration_seconds: Call duration.
        appointment_id: ID of booked appointment (if any).
        sms_sent: Whether a confirmation SMS was sent.
        escalation_level: Emergency escalation level (if any).
        transcript: Full conversation transcript.
        db_url: Database connection URL.

    Returns:
        Dict with the created log entry ID.
    """
    log_id = str(uuid4())
    db = db_url or os.getenv("DB_URL", "")
    now = datetime.now()

    logger.info(
        "Logging call: caller=%s reason=%s outcome=%s",
        caller_number, call_reason, outcome,
    )

    try:
        if db:
            conn = await asyncpg.connect(db)
            try:
                await conn.execute(
                    """
                    INSERT INTO call_logs
                        (id, caller_number, call_start, call_end, duration_seconds,
                         call_reason, outcome, summary, transcript, appointment_id,
                         sms_sent, escalation_level, created_at, updated_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                    """,
                    log_id,
                    caller_number,
                    now,
                    now,
                    duration_seconds,
                    call_reason,
                    outcome,
                    summary,
                    transcript,
                    appointment_id,
                    sms_sent,
                    escalation_level,
                    now,
                    now,
                )
            finally:
                await conn.close()

        logger.info("Call logged: id=%s", log_id)
        return {
            "success": True,
            "log_id": log_id,
        }

    except Exception as e:
        logger.error("Failed to log call: %s", e)
        return {
            "success": False,
            "error": str(e),
        }


async def log_state_transition(
    call_id: str,
    from_state: str | None,
    to_state: str,
    trigger_event: str = "",
    metadata: dict | None = None,
    db_url: str | None = None,
) -> None:
    """Log a conversation state transition for the audit trail.

    Args:
        call_id: The call log ID.
        from_state: Previous conversation state.
        to_state: New conversation state.
        trigger_event: What triggered the transition.
        metadata: Additional context data.
        db_url: Database connection URL.
    """
    db = db_url or os.getenv("DB_URL", "")

    try:
        if db:
            conn = await asyncpg.connect(db)
            try:
                import json

                await conn.execute(
                    """
                    INSERT INTO conversation_states
                        (id, call_id, from_state, to_state, trigger_event,
                         metadata, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    """,
                    str(uuid4()),
                    call_id,
                    from_state,
                    to_state,
                    trigger_event,
                    json.dumps(metadata or {}),
                    datetime.now(),
                )
            finally:
                await conn.close()
    except Exception as e:
        logger.error("Failed to log state transition: %s", e)
