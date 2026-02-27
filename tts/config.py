"""Configuration for the Kokoro TTS microservice."""

from pydantic_settings import BaseSettings


class TTSConfig(BaseSettings):
    """Text-to-speech service configuration.

    All values can be overridden via environment variables.
    """

    voice: str = "af_default"
    speed: float = 1.0
    sample_rate: int = 24000
    host: str = "0.0.0.0"
    port: int = 8002
    lang_code: str = "a"  # American English for Kokoro

    model_config = {"env_prefix": "KOKORO_", "env_file": ".env", "extra": "ignore"}


config = TTSConfig()
