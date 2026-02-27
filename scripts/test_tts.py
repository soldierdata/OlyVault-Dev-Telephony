#!/usr/bin/env python3
"""Test the TTS service independently."""

import asyncio
import sys

import httpx


async def test_tts_health():
    """Check TTS service health."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get("http://localhost:8002/health")
        print(f"TTS Health: {response.json()}")
        return response.status_code == 200


async def test_tts_synthesize(text: str = "Hello, thank you for calling Smile Dental. How can I help you today?"):
    """Test text-to-speech synthesis."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "http://localhost:8002/synthesize",
            json={"text": text},
        )

        if response.status_code == 200:
            audio_bytes = response.content
            processing_time = response.headers.get("X-Processing-Time", "?")
            audio_duration = response.headers.get("X-Audio-Duration", "?")
            print(f"Synthesis successful:")
            print(f"  Text length: {len(text)} chars")
            print(f"  Audio size: {len(audio_bytes)} bytes")
            print(f"  Processing time: {processing_time}s")
            print(f"  Audio duration: {audio_duration}s")

            # Save to file for manual review
            output_path = "test_output.wav"
            with open(output_path, "wb") as f:
                f.write(audio_bytes)
            print(f"  Saved to: {output_path}")
        else:
            print(f"Synthesis failed: {response.status_code} {response.text}")


async def main():
    """Run TTS tests."""
    print("\n=== TTS Service Test ===\n")

    healthy = await test_tts_health()
    if not healthy:
        print("TTS service is not healthy. Exiting.")
        sys.exit(1)

    text = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    await test_tts_synthesize(text or "Hello, thank you for calling Smile Dental.")

    print("\n=== TTS Test Complete ===\n")


if __name__ == "__main__":
    asyncio.run(main())
