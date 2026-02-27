"""Audio format conversion helpers for the voice pipeline.

Handles conversions between PCM, WAV, and mu-law formats used
in telephony and speech processing.
"""

import io
import struct
from typing import Final

import numpy as np
import soundfile as sf

# mu-law compression constants
MULAW_BIAS: Final[int] = 0x84
MULAW_CLIP: Final[int] = 32635
MULAW_MAX: Final[int] = 0x1FFF

# Lookup table for mu-law expansion
_MULAW_DECODE_TABLE: list[int] = []


def _build_mulaw_table() -> list[int]:
    """Build the mu-law decode lookup table."""
    table = []
    for i in range(256):
        val = ~i
        sign = val & 0x80
        exponent = (val >> 4) & 0x07
        mantissa = val & 0x0F
        sample = ((mantissa << 3) + MULAW_BIAS) << exponent
        sample -= MULAW_BIAS
        if sign != 0:
            sample = -sample
        table.append(sample)
    return table


_MULAW_DECODE_TABLE = _build_mulaw_table()


def pcm_to_wav(
    pcm_data: bytes,
    sample_rate: int = 16000,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    """Convert raw PCM audio to WAV format.

    Args:
        pcm_data: Raw PCM bytes (signed integer).
        sample_rate: Sample rate in Hz.
        channels: Number of audio channels (1=mono, 2=stereo).
        sample_width: Bytes per sample (2=16-bit).

    Returns:
        Complete WAV file as bytes.
    """
    if sample_width == 2:
        dtype = np.int16
        subtype = "PCM_16"
    elif sample_width == 4:
        dtype = np.int32
        subtype = "PCM_32"
    else:
        raise ValueError(f"Unsupported sample width: {sample_width}")

    audio = np.frombuffer(pcm_data, dtype=dtype)
    if channels > 1:
        audio = audio.reshape(-1, channels)

    buf = io.BytesIO()
    sf.write(buf, audio, sample_rate, format="WAV", subtype=subtype)
    buf.seek(0)
    return buf.read()


def wav_to_pcm(wav_data: bytes) -> tuple[bytes, int, int]:
    """Extract raw PCM data from a WAV file.

    Args:
        wav_data: WAV file contents as bytes.

    Returns:
        Tuple of (pcm_bytes, sample_rate, num_channels).
    """
    buf = io.BytesIO(wav_data)
    audio, sample_rate = sf.read(buf, dtype="int16")
    channels = 1 if len(audio.shape) == 1 else audio.shape[1]
    return audio.tobytes(), sample_rate, channels


def resample_audio(
    audio_data: bytes,
    from_rate: int,
    to_rate: int,
    sample_width: int = 2,
) -> bytes:
    """Resample audio from one sample rate to another.

    Uses linear interpolation for simplicity and speed.

    Args:
        audio_data: Raw PCM bytes.
        from_rate: Source sample rate.
        to_rate: Target sample rate.
        sample_width: Bytes per sample (default 2 = 16-bit).

    Returns:
        Resampled PCM bytes.
    """
    if from_rate == to_rate:
        return audio_data

    dtype = np.int16 if sample_width == 2 else np.int32
    audio = np.frombuffer(audio_data, dtype=dtype).astype(np.float64)

    # Calculate resampling ratio
    ratio = to_rate / from_rate
    new_length = int(len(audio) * ratio)

    # Linear interpolation
    x_old = np.linspace(0, 1, len(audio))
    x_new = np.linspace(0, 1, new_length)
    resampled = np.interp(x_new, x_old, audio)

    return resampled.astype(dtype).tobytes()


def mulaw_to_pcm(mulaw_data: bytes) -> bytes:
    """Convert mu-law encoded audio to 16-bit PCM.

    Mu-law is the standard encoding used in North American telephony.

    Args:
        mulaw_data: Mu-law encoded bytes (1 byte per sample).

    Returns:
        16-bit PCM bytes (2 bytes per sample).
    """
    pcm_samples = []
    for byte_val in mulaw_data:
        pcm_samples.append(_MULAW_DECODE_TABLE[byte_val])
    return struct.pack(f"<{len(pcm_samples)}h", *pcm_samples)


def pcm_to_mulaw(pcm_data: bytes) -> bytes:
    """Convert 16-bit PCM audio to mu-law encoding.

    Args:
        pcm_data: 16-bit signed PCM bytes.

    Returns:
        Mu-law encoded bytes (1 byte per sample).
    """
    samples = np.frombuffer(pcm_data, dtype=np.int16)
    mulaw_bytes = bytearray(len(samples))

    for i, sample in enumerate(samples):
        sign = 0
        if sample < 0:
            sign = 0x80
            sample = -sample

        sample = min(sample, MULAW_CLIP)
        sample += MULAW_BIAS

        exponent = 7
        for exp in range(7, 0, -1):
            if sample >= (1 << (exp + 3)):
                exponent = exp
                break

        mantissa = (sample >> (exponent + 3)) & 0x0F
        mulaw_byte = ~(sign | (exponent << 4) | mantissa) & 0xFF
        mulaw_bytes[i] = mulaw_byte

    return bytes(mulaw_bytes)


def get_audio_duration(
    audio_data: bytes,
    sample_rate: int = 16000,
    sample_width: int = 2,
    channels: int = 1,
) -> float:
    """Calculate audio duration in seconds.

    Args:
        audio_data: Raw PCM audio bytes.
        sample_rate: Sample rate in Hz.
        sample_width: Bytes per sample.
        channels: Number of channels.

    Returns:
        Duration in seconds.
    """
    num_samples = len(audio_data) / (sample_width * channels)
    return num_samples / sample_rate
