"""LLM tool definitions for the dental AI voice agent.

These tools are exposed to the LLM via function calling and allow it
to interact with the scheduling system, SMS service, and call logging.
"""

from agent.tools.book_appointment import book_appointment_tool
from agent.tools.check_availability import check_availability_tool
from agent.tools.escalate_emergency import escalate_emergency_tool
from agent.tools.log_interaction import log_interaction_tool
from agent.tools.send_confirmation import send_confirmation_tool

# Tool definitions for the LLM
TOOL_DEFINITIONS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "check_available_slots",
            "description": (
                "Check available appointment slots for a given date range and "
                "optional procedure type. Call this before offering appointment "
                "times to the caller."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "description": (
                            "ISO date string (YYYY-MM-DD). Default to tomorrow if "
                            "caller says 'soon' or 'as soon as possible'."
                        ),
                    },
                    "end_date": {
                        "type": "string",
                        "description": (
                            "ISO date string (YYYY-MM-DD). Default to 2 weeks from "
                            "start_date if not specified."
                        ),
                    },
                    "procedure_type": {
                        "type": "string",
                        "enum": [
                            "cleaning", "exam", "emergency", "filling", "crown",
                            "root_canal", "extraction", "whitening", "consultation",
                            "other",
                        ],
                        "description": "Type of dental procedure.",
                    },
                    "preferred_time": {
                        "type": "string",
                        "enum": ["morning", "afternoon", "any"],
                        "description": "Caller's time preference.",
                    },
                },
                "required": ["start_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": (
                "Book a confirmed appointment. Only call this AFTER the caller "
                "has verbally confirmed the date, time, and details."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "slot_id": {
                        "type": "string",
                        "description": "The ID of the selected time slot.",
                    },
                    "patient_name": {
                        "type": "string",
                        "description": "Full name of the patient.",
                    },
                    "patient_phone": {
                        "type": "string",
                        "description": "Phone number with area code.",
                    },
                    "is_new_patient": {
                        "type": "boolean",
                        "description": "True if they've never been to this practice.",
                    },
                    "procedure_type": {
                        "type": "string",
                        "description": "Type of appointment.",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Additional notes from the caller.",
                    },
                },
                "required": [
                    "slot_id", "patient_name", "patient_phone",
                    "is_new_patient", "procedure_type",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_sms_confirmation",
            "description": (
                "Send a confirmation text to the patient. Call this immediately "
                "after successful booking."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "phone_number": {
                        "type": "string",
                        "description": "Patient's phone number.",
                    },
                    "appointment_date": {
                        "type": "string",
                        "description": "Human-readable date (e.g., 'Tuesday, March 5th').",
                    },
                    "appointment_time": {
                        "type": "string",
                        "description": "Human-readable time (e.g., '2:30 PM').",
                    },
                },
                "required": ["phone_number", "appointment_date", "appointment_time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_to_emergency",
            "description": (
                "Flag a call as a dental emergency requiring urgent dentist "
                "callback. Use when the caller describes severe symptoms that "
                "aren't life-threatening but need prompt attention."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_name": {
                        "type": "string",
                        "description": "Name of the caller.",
                    },
                    "patient_phone": {
                        "type": "string",
                        "description": "Callback number.",
                    },
                    "severity": {
                        "type": "string",
                        "enum": ["urgent", "same_day", "next_day"],
                        "description": (
                            "urgent = callback within 1 hour, "
                            "same_day = callback today, "
                            "next_day = callback within 24 hours."
                        ),
                    },
                    "description": {
                        "type": "string",
                        "description": "Brief description of the emergency.",
                    },
                },
                "required": ["patient_name", "patient_phone", "severity", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "request_human_callback",
            "description": (
                "Log a request for office staff to call the patient back. "
                "Use when the caller's needs can't be met by the AI."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_name": {
                        "type": "string",
                        "description": "Name of the caller.",
                    },
                    "patient_phone": {
                        "type": "string",
                        "description": "Callback number.",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Brief summary of why they need a human.",
                    },
                },
                "required": ["patient_name", "patient_phone", "reason"],
            },
        },
    },
]

__all__ = [
    "TOOL_DEFINITIONS",
    "check_availability_tool",
    "book_appointment_tool",
    "send_confirmation_tool",
    "escalate_emergency_tool",
    "log_interaction_tool",
]
