"""SIP/WebSocket inbound call handler.

Accepts inbound SIP calls from Telnyx or Twilio, streams audio
bidirectionally over WebSocket, and routes through the voice pipeline.
"""

import asyncio
import json
import logging
from datetime import datetime
from uuid import uuid4

import httpx
import websockets
from websockets.server import serve as ws_serve

from config import AppConfig
from agent.conversation import ConversationManager, ConversationState
from agent.pipeline import VoiceAgentPipeline
from agent.utils.audio_utils import mulaw_to_pcm, pcm_to_mulaw

logger = logging.getLogger(__name__)

# Audio format constants for telephony
TELEPHONY_SAMPLE_RATE = 8000  # 8kHz for phone calls
PIPELINE_SAMPLE_RATE = 16000  # 16kHz for STT


class SIPCallHandler:
    """Handles inbound SIP calls via WebSocket media streams.

    Supports both Telnyx and Twilio SIP providers. Audio is streamed
    bidirectionally: inbound audio goes to STT, LLM response goes
    through TTS and back to the caller.
    """

    def __init__(
        self,
        config: AppConfig,
        pipeline: VoiceAgentPipeline,
    ) -> None:
        self.config = config
        self.pipeline = pipeline
        self._server = None
        self._active_calls: dict[str, ConversationManager] = {}

    async def start(self, host: str = "0.0.0.0", port: int = 8000) -> None:
        """Start the WebSocket server for SIP media streams.

        Args:
            host: Bind address.
            port: Bind port.
        """
        self._server = await ws_serve(
            self._handle_connection,
            host,
            port,
            ping_interval=20,
            ping_timeout=20,
        )
        logger.info("SIP WebSocket server started on %s:%d", host, port)

    async def stop(self) -> None:
        """Stop the WebSocket server."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            logger.info("SIP WebSocket server stopped")

    async def _handle_connection(
        self, websocket: websockets.WebSocketServerProtocol
    ) -> None:
        """Handle a new WebSocket connection (inbound call).

        Protocol varies by provider:
        - Telnyx: JSON messages with media events
        - Twilio: JSON messages with media streams
        """
        call_id = str(uuid4())
        caller_number = "unknown"
        conversation = ConversationManager(call_id, caller_number)
        self._active_calls[call_id] = conversation

        logger.info("New inbound call: call_id=%s", call_id)

        audio_buffer = bytearray()
        message_history = [
            {"role": "system", "content": self.pipeline.get_system_prompt()},
        ]

        try:
            # Start with greeting
            await conversation.transition(
                ConversationState.GREETING,
                trigger="call_connected",
            )

            # Generate greeting audio
            greeting_text = (
                f"Thank you for calling {self.config.office.practice_name}. "
                "This is an AI assistant. How can I help you today?"
            )
            greeting_audio = await self._synthesize_speech(greeting_text)
            if greeting_audio:
                await self._send_audio(websocket, greeting_audio)

            message_history.append({"role": "assistant", "content": greeting_text})

            await conversation.transition(
                ConversationState.IDENTIFY_REASON,
                trigger="greeting_complete",
            )

            # Main conversation loop
            async for message in websocket:
                if isinstance(message, str):
                    # JSON control message
                    data = json.loads(message)
                    event_type = data.get("event", data.get("type", ""))

                    if event_type in ("media", "stream"):
                        # Extract audio payload
                        media = data.get("media", {})
                        payload = media.get("payload", "")
                        if payload:
                            import base64

                            audio_chunk = base64.b64decode(payload)
                            # Convert from mu-law to PCM
                            pcm_chunk = mulaw_to_pcm(audio_chunk)
                            audio_buffer.extend(pcm_chunk)

                    elif event_type == "start":
                        # Call started — extract caller info
                        start_data = data.get("start", data)
                        caller_number = start_data.get(
                            "from", start_data.get("caller", "unknown")
                        )
                        conversation.context.caller_number = caller_number
                        logger.info(
                            "Call started: call_id=%s from=%s",
                            call_id, caller_number,
                        )

                    elif event_type in ("stop", "end", "hangup"):
                        logger.info("Call ended: call_id=%s", call_id)
                        break

                elif isinstance(message, bytes):
                    # Raw audio bytes
                    pcm_chunk = mulaw_to_pcm(message)
                    audio_buffer.extend(pcm_chunk)

                # Process audio buffer when we have enough (~2 seconds)
                if len(audio_buffer) >= PIPELINE_SAMPLE_RATE * 2 * 2:  # 2 sec at 16kHz 16-bit
                    # Transcribe
                    user_text = await self._transcribe_audio(bytes(audio_buffer))
                    audio_buffer.clear()

                    if user_text and user_text.strip():
                        logger.info("User said: %s", user_text)

                        # Process through LLM
                        response_text, message_history = (
                            await self.pipeline.process_text_turn(
                                user_text, conversation, message_history
                            )
                        )

                        if response_text:
                            logger.info("Agent says: %s", response_text)
                            # Synthesize and send audio
                            response_audio = await self._synthesize_speech(
                                response_text
                            )
                            if response_audio:
                                await self._send_audio(websocket, response_audio)

        except websockets.exceptions.ConnectionClosed:
            logger.info("WebSocket connection closed: call_id=%s", call_id)
        except Exception as e:
            logger.error("Call handling error: call_id=%s error=%s", call_id, e)
        finally:
            # Log the completed call
            try:
                from agent.tools.log_interaction import log_interaction_tool

                await log_interaction_tool(
                    caller_number=conversation.context.caller_number,
                    call_reason=conversation.context.call_reason or "unknown",
                    outcome=conversation.get_outcome(),
                    summary=conversation.get_summary(),
                    duration_seconds=conversation.get_duration_seconds(),
                    appointment_id=conversation.context.appointment_id or None,
                    sms_sent=conversation.context.sms_sent,
                    escalation_level=conversation.context.escalation_level or None,
                )
            except Exception as e:
                logger.error("Failed to log call: %s", e)

            self._active_calls.pop(call_id, None)
            logger.info(
                "Call complete: call_id=%s duration=%ds outcome=%s",
                call_id,
                conversation.get_duration_seconds(),
                conversation.get_outcome(),
            )

    async def _transcribe_audio(self, audio_data: bytes) -> str:
        """Send audio to the STT service for transcription.

        Args:
            audio_data: PCM audio bytes (16kHz, 16-bit, mono).

        Returns:
            Transcribed text.
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                files = {"file": ("audio.wav", audio_data, "audio/wav")}
                response = await client.post(
                    f"{self.config.ai.stt_host}/transcribe",
                    files=files,
                )
                response.raise_for_status()
                result = response.json()
                return result.get("text", "")
        except Exception as e:
            logger.error("STT transcription failed: %s", e)
            return ""

    async def _synthesize_speech(self, text: str) -> bytes | None:
        """Send text to the TTS service for synthesis.

        Args:
            text: Text to synthesize.

        Returns:
            Audio bytes (WAV format), or None on failure.
        """
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.config.ai.tts_host}/synthesize",
                    json={
                        "text": text,
                        "voice": self.config.ai.kokoro_voice,
                        "speed": self.config.ai.kokoro_speed,
                    },
                )
                response.raise_for_status()
                return response.content
        except Exception as e:
            logger.error("TTS synthesis failed: %s", e)
            return None

    async def _send_audio(
        self,
        websocket: websockets.WebSocketServerProtocol,
        audio_data: bytes,
    ) -> None:
        """Send audio back to the caller via WebSocket.

        Converts audio to the format expected by the SIP provider
        and sends it as media events.

        Args:
            websocket: Active WebSocket connection.
            audio_data: Audio data (WAV or PCM format).
        """
        import base64
        from agent.utils.audio_utils import wav_to_pcm, resample_audio

        try:
            # Convert WAV to PCM if needed
            if audio_data[:4] == b"RIFF":
                pcm_data, sample_rate, _channels = wav_to_pcm(audio_data)
            else:
                pcm_data = audio_data
                sample_rate = PIPELINE_SAMPLE_RATE

            # Resample to telephony rate
            if sample_rate != TELEPHONY_SAMPLE_RATE:
                pcm_data = resample_audio(
                    pcm_data, sample_rate, TELEPHONY_SAMPLE_RATE
                )

            # Convert to mu-law for telephony
            mulaw_data = pcm_to_mulaw(pcm_data)

            # Send as base64-encoded media event
            chunk_size = 640  # 80ms at 8kHz
            for i in range(0, len(mulaw_data), chunk_size):
                chunk = mulaw_data[i : i + chunk_size]
                event = {
                    "event": "media",
                    "media": {
                        "payload": base64.b64encode(chunk).decode("utf-8"),
                    },
                }
                await websocket.send(json.dumps(event))
                # Pace the audio to real-time
                await asyncio.sleep(0.08)  # 80ms per chunk

        except Exception as e:
            logger.error("Failed to send audio: %s", e)
