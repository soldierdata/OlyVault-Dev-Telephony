"""Tool: Escalate a dental emergency for urgent callback."""

import logging
import os
from datetime import datetime
from uuid import uuid4

import asyncpg

logger = logging.getLogger(__name__)


async def escalate_emergency_tool(
    patient_name: str,
    patient_phone: str,
    severity: str,
    description: str,
    call_id: str | None = None,
    db_url: str | None = None,
) -> dict:
    """Flag a call as a dental emergency requiring urgent dentist callback.

    Records the escalation in the database and returns confirmation.

    Args:
        patient_name: Name of the caller.
        patient_phone: Callback phone number.
        severity: "urgent" (1hr), "same_day", or "next_day".
        description: Brief description of the emergency.
        call_id: Associated call log ID (if available).
        db_url: Database connection URL.

    Returns:
        Dict with escalation confirmation.
    """
    valid_severities = {"urgent", "same_day", "next_day"}
    if severity not in valid_severities:
        severity = "same_day"

    escalation_id = str(uuid4())
    db = db_url or os.getenv("DB_URL", "")

    logger.warning(
        "EMERGENCY ESCALATION: severity=%s patient=%s phone=%s desc=%s",
        severity, patient_name, patient_phone, description,
    )

    # Store in database
    try:
        if db:
            conn = await asyncpg.connect(db)
            try:
                await conn.execute(
                    """
                    INSERT INTO emergency_escalations
                        (id, call_id, patient_name, patient_phone, severity,
                         description, status, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, 'pending', $7)
                    """,
                    escalation_id,
                    call_id,
                    patient_name,
                    patient_phone,
                    severity,
                    description,
                    datetime.now(),
                )
            finally:
                await conn.close()
    except Exception as e:
        logger.error("Failed to store escalation in DB: %s", e)
        # Continue even if DB write fails — the log is critical

    severity_messages = {
        "urgent": "The on-call dentist will call you back within 1 hour.",
        "same_day": "A member of our team will call you back today.",
        "next_day": "A member of our team will call you back within 24 hours.",
    }

    return {
        "success": True,
        "escalation_id": escalation_id,
        "severity": severity,
        "message": severity_messages.get(severity, "Someone will call you back soon."),
        "callback_timeframe": severity,
    }
