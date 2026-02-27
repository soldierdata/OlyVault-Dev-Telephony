"""Configuration for the faster-whisper STT microservice."""

import torch
from pydantic_settings import BaseSettings


class STTConfig(BaseSettings):
    """Speech-to-text service configuration.

    All values can be overridden via environment variables.
    """

    model_size: str = "base.en"
    language: str = "en"
    beam_size: int = 5
    vad_filter: bool = True
    compute_type: str = "int8"
    device: str = "auto"
    host: str = "0.0.0.0"
    port: int = 8001

    model_config = {"env_prefix": "WHISPER_", "env_file": ".env", "extra": "ignore"}

    def get_device(self) -> str:
        """Detect the best available device."""
        if self.device != "auto":
            return self.device
        return "cuda" if torch.cuda.is_available() else "cpu"

    def get_compute_type(self) -> str:
        """Select compute type based on device."""
        if self.get_device() == "cuda":
            return "float16"
        return self.compute_type


config = STTConfig()
