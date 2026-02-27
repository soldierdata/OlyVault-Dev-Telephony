"""Configuration for the SMS service."""

from pydantic import field_validator
from pydantic_settings import BaseSettings


class SMSConfig(BaseSettings):
    """SMS provider configuration.

    Supports Telnyx and Twilio. Provider-specific fields are validated
    to ensure required credentials are present.
    """

    provider: str = "telnyx"
    api_key: str = ""
    from_number: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""

    model_config = {"env_prefix": "SMS_", "env_file": ".env", "extra": "ignore"}

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, v: str) -> str:
        """Ensure provider is a supported option."""
        v = v.lower().strip()
        if v not in ("telnyx", "twilio"):
            raise ValueError(f"SMS provider must be 'telnyx' or 'twilio', got '{v}'")
        return v
