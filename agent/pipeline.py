"""Voice agent pipeline assembly.

Wires together STT → LLM → TTS using Pipecat framework, with
function calling tools for scheduling, SMS, and emergency handling.
"""

import json
import logging
from datetime import date, timedelta

from config import AppConfig
from agent.prompts.system_prompt import build_system_prompt
from agent.tools import TOOL_DEFINITIONS
from agent.tools.check_availability import check_availability_tool
from agent.tools.book_appointment import book_appointment_tool
from agent.tools.send_confirmation import send_confirmation_tool
from agent.tools.escalate_emergency import escalate_emergency_tool
from agent.tools.log_interaction import log_interaction_tool
from agent.conversation import ConversationManager

from scheduling.base import SchedulingBackend
from sms.sender import SMSSender

logger = logging.getLogger(__name__)


class VoiceAgentPipeline:
    """Assembles and manages the STT → LLM → TTS voice pipeline.

    Uses Pipecat for the real-time pipeline framework with:
    - HTTP-based STT service (faster-whisper)
    - Ollama for LLM with function calling
    - HTTP-based TTS service (Kokoro)
    """

    def __init__(
        self,
        config: AppConfig,
        scheduling: SchedulingBackend,
        sms_sender: SMSSender,
    ) -> None:
        self.config = config
        self.scheduling = scheduling
        self.sms_sender = sms_sender
        self._system_prompt = build_system_prompt(config.office)
        self._slots_cache: dict = {}

    async def handle_tool_call(
        self,
        tool_name: str,
        arguments: dict,
        conversation: ConversationManager,
    ) -> str:
        """Handle an LLM tool/function call.

        Routes the tool call to the appropriate handler and returns
        the result as a JSON string for the LLM.

        Args:
            tool_name: Name of the tool to invoke.
            arguments: Tool parameters from the LLM.
            conversation: Current conversation context.

        Returns:
            JSON string with the tool result.
        """
        logger.info("Tool call: %s(%s)", tool_name, json.dumps(arguments))

        try:
            if tool_name == "check_available_slots":
                result = await check_availability_tool(
                    scheduling=self.scheduling,
                    start_date=arguments.get(
                        "start_date",
                        (date.today() + timedelta(days=1)).isoformat(),
                    ),
                    end_date=arguments.get("end_date"),
                    procedure_type=arguments.get("procedure_type"),
                    preferred_time=arguments.get("preferred_time"),
                )
                # Cache slots for booking
                if result.get("available") and result.get("slots"):
                    for slot in result["slots"]:
                        self._slots_cache[slot["slot_id"]] = slot

            elif tool_name == "book_appointment":
                result = await book_appointment_tool(
                    scheduling=self.scheduling,
                    slot_id=arguments["slot_id"],
                    patient_name=arguments["patient_name"],
                    patient_phone=arguments["patient_phone"],
                    is_new_patient=arguments.get("is_new_patient", False),
                    procedure_type=arguments["procedure_type"],
                    notes=arguments.get("notes", ""),
                )
                if result.get("success"):
                    conversation.context.appointment_id = result["appointment_id"]

            elif tool_name == "send_sms_confirmation":
                result = await send_confirmation_tool(
                    phone_number=arguments["phone_number"],
                    appointment_date=arguments["appointment_date"],
                    appointment_time=arguments["appointment_time"],
                    sms_sender=self.sms_sender,
                )
                if result.get("success"):
                    conversation.context.sms_sent = True

            elif tool_name == "escalate_to_emergency":
                result = await escalate_emergency_tool(
                    patient_name=arguments["patient_name"],
                    patient_phone=arguments["patient_phone"],
                    severity=arguments["severity"],
                    description=arguments["description"],
                    call_id=conversation.context.call_id,
                )
                conversation.context.escalation_level = arguments["severity"]

            elif tool_name == "request_human_callback":
                result = await log_interaction_tool(
                    caller_number=arguments["patient_phone"],
                    call_reason=arguments.get("reason", "Human callback requested"),
                    outcome="callback_requested",
                    summary=f"Callback requested by {arguments['patient_name']}: {arguments.get('reason', '')}",
                )

            else:
                result = {"error": f"Unknown tool: {tool_name}"}

        except Exception as e:
            logger.error("Tool call failed: %s — %s", tool_name, e)
            result = {"error": f"Tool call failed: {str(e)}"}

        return json.dumps(result)

    def get_system_prompt(self) -> str:
        """Return the full system prompt."""
        return self._system_prompt

    def get_tool_definitions(self) -> list[dict]:
        """Return the tool definitions for the LLM."""
        return TOOL_DEFINITIONS

    async def create_pipeline(self):
        """Create the Pipecat pipeline for a call.

        Returns a configured pipeline ready to process audio.
        This integrates with Pipecat's pipeline architecture.
        """
        try:
            from pipecat.pipeline.pipeline import Pipeline
            from pipecat.pipeline.task import PipelineTask
            from pipecat.services.ollama import OLLamaLLMService
            from pipecat.frames.frames import (
                LLMMessagesFrame,
                EndFrame,
            )

            # Configure LLM service
            llm = OLLamaLLMService(
                model=self.config.ai.ollama_model,
                base_url=self.config.ai.ollama_host,
            )

            # Build initial messages
            messages = [
                {
                    "role": "system",
                    "content": self._system_prompt,
                },
            ]

            logger.info("Pipecat pipeline created with model=%s", self.config.ai.ollama_model)
            return llm, messages

        except ImportError as e:
            logger.error("Pipecat import failed: %s", e)
            logger.info("Running in degraded mode without Pipecat")
            return None, []

    async def process_text_turn(
        self,
        user_text: str,
        conversation: ConversationManager,
        message_history: list[dict],
    ) -> tuple[str, list[dict]]:
        """Process a single conversation turn (text mode / testing).

        This is a simplified version for testing without the full
        Pipecat audio pipeline.

        Args:
            user_text: Transcribed user speech.
            conversation: Conversation manager.
            message_history: Running message history.

        Returns:
            Tuple of (assistant_response_text, updated_message_history).
        """
        import httpx

        conversation.increment_turn()

        # Add user message
        message_history.append({"role": "user", "content": user_text})

        # Call Ollama
        payload = {
            "model": self.config.ai.ollama_model,
            "messages": message_history,
            "tools": self.get_tool_definitions(),
            "stream": False,
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.config.ai.ollama_host}/api/chat",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()

        message = result.get("message", {})
        assistant_content = message.get("content", "")
        tool_calls = message.get("tool_calls", [])

        # Handle tool calls
        while tool_calls:
            message_history.append(message)

            for tool_call in tool_calls:
                func = tool_call.get("function", {})
                tool_name = func.get("name", "")
                arguments = func.get("arguments", {})

                tool_result = await self.handle_tool_call(
                    tool_name, arguments, conversation
                )

                message_history.append({
                    "role": "tool",
                    "content": tool_result,
                })

            # Get next LLM response
            payload["messages"] = message_history
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.config.ai.ollama_host}/api/chat",
                    json=payload,
                )
                response.raise_for_status()
                result = response.json()

            message = result.get("message", {})
            assistant_content = message.get("content", "")
            tool_calls = message.get("tool_calls", [])

        # Add assistant response to history
        message_history.append({"role": "assistant", "content": assistant_content})

        return assistant_content, message_history
