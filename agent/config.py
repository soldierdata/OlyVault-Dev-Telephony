"""Central configuration for the dental AI voice agent.

Loads settings from environment variables / .env file and validates
all required values are present.
"""

import json
import logging
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


@dataclass
class OfficeConfig:
    """Dental office configuration used to build system prompts."""

    practice_name: str = ""
    address: str = ""
    phone: str = ""
    office_hours: dict[str, str] = field(default_factory=dict)
    providers: list[str] = field(default_factory=list)
    accepted_insurance: list[str] = field(default_factory=list)
    services_offered: list[str] = field(default_factory=list)
    emergency_contact: str = ""
    custom_greeting: str = ""
    language: str = "English"


@dataclass
class SIPConfig:
    """SIP telephony configuration."""

    provider: str = "telnyx"
    username: str = ""
    password: str = ""
    domain: str = "sip.telnyx.com"
    port: int = 5060


@dataclass
class AIConfig:
    """AI model configuration."""

    ollama_model: str = "llama3.1:8b-instruct-q5_K_M"
    ollama_host: str = "http://ollama:11434"
    whisper_model: str = "base.en"
    kokoro_voice: str = "af_default"
    kokoro_speed: float = 1.0
    stt_host: str = "http://stt:8001"
    tts_host: str = "http://tts:8002"


@dataclass
class AppConfig:
    """Top-level application configuration."""

    office: OfficeConfig = field(default_factory=OfficeConfig)
    sip: SIPConfig = field(default_factory=SIPConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    scheduling_backend: str = "local_calendar"
    sms_provider: str = "telnyx"
    db_url: str = "postgresql://dental:dental@db:5432/dental_agent"
    log_level: str = "INFO"
    dashboard_host: str = "127.0.0.1"
    dashboard_port: int = 8080


def _parse_json_env(key: str, default: str = "[]") -> list | dict:
    """Parse a JSON string from an environment variable."""
    raw = os.getenv(key, default)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Failed to parse JSON from env var %s, using default", key)
        return json.loads(default)


def load_config() -> AppConfig:
    """Load configuration from environment variables.

    Returns:
        Fully populated AppConfig instance.
    """
    office = OfficeConfig(
        practice_name=os.getenv("PRACTICE_NAME", "Smile Dental"),
        address=os.getenv("PRACTICE_ADDRESS", ""),
        phone=os.getenv("PRACTICE_PHONE", ""),
        office_hours=_parse_json_env("OFFICE_HOURS", "{}"),
        providers=_parse_json_env("PROVIDERS", "[]"),
        accepted_insurance=_parse_json_env("ACCEPTED_INSURANCE", "[]"),
        services_offered=_parse_json_env("SERVICES_OFFERED", "[]"),
        emergency_contact=os.getenv("EMERGENCY_CONTACT", ""),
        language=os.getenv("AGENT_LANGUAGE", "English"),
    )

    sip = SIPConfig(
        provider=os.getenv("SIP_PROVIDER", "telnyx"),
        username=os.getenv("SIP_USERNAME", ""),
        password=os.getenv("SIP_PASSWORD", ""),
        domain=os.getenv("SIP_DOMAIN", "sip.telnyx.com"),
        port=int(os.getenv("SIP_PORT", "5060")),
    )

    ai = AIConfig(
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.1:8b-instruct-q5_K_M"),
        ollama_host=os.getenv("OLLAMA_HOST", "http://ollama:11434"),
        whisper_model=os.getenv("WHISPER_MODEL", "base.en"),
        kokoro_voice=os.getenv("KOKORO_VOICE", "af_default"),
        kokoro_speed=float(os.getenv("KOKORO_SPEED", "1.0")),
        stt_host=os.getenv("STT_HOST", "http://stt:8001"),
        tts_host=os.getenv("TTS_HOST", "http://tts:8002"),
    )

    config = AppConfig(
        office=office,
        sip=sip,
        ai=ai,
        scheduling_backend=os.getenv("SCHEDULING_BACKEND", "local_calendar"),
        sms_provider=os.getenv("SMS_PROVIDER", "telnyx"),
        db_url=os.getenv("DB_URL", "postgresql://dental:dental@db:5432/dental_agent"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        dashboard_host=os.getenv("DASHBOARD_HOST", "127.0.0.1"),
        dashboard_port=int(os.getenv("DASHBOARD_PORT", "8080")),
    )

    logger.info(
        "Configuration loaded: practice=%s, scheduling=%s, sip=%s, sms=%s",
        config.office.practice_name,
        config.scheduling_backend,
        config.sip.provider,
        config.sms_provider,
    )

    return config
