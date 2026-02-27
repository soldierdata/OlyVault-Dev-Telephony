#!/usr/bin/env python3
"""Health check script — verifies all services are running and responsive."""

import asyncio
import sys

import httpx


SERVICES = [
    ("Agent", "http://localhost:8000/health"),
    ("STT (Whisper)", "http://localhost:8001/health"),
    ("TTS (Kokoro)", "http://localhost:8002/health"),
    ("Dashboard", "http://localhost:8080/health"),
    ("Ollama", "http://localhost:11434/api/tags"),
]


async def check_service(name: str, url: str) -> bool:
    """Check if a service is healthy.

    Args:
        name: Service display name.
        url: Health check URL.

    Returns:
        True if healthy.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)
            if response.status_code == 200:
                print(f"  \033[32m✓\033[0m {name}: healthy")
                return True
            else:
                print(f"  \033[31m✗\033[0m {name}: status {response.status_code}")
                return False
    except httpx.ConnectError:
        print(f"  \033[31m✗\033[0m {name}: connection refused")
        return False
    except Exception as e:
        print(f"  \033[31m✗\033[0m {name}: {e}")
        return False


async def check_database() -> bool:
    """Check PostgreSQL connectivity."""
    try:
        import asyncpg

        conn = await asyncpg.connect(
            "postgresql://dental:dental@localhost:5432/dental_agent"
        )
        await conn.fetchval("SELECT 1")
        await conn.close()
        print("  \033[32m✓\033[0m Database: healthy")
        return True
    except Exception as e:
        print(f"  \033[31m✗\033[0m Database: {e}")
        return False


async def main() -> None:
    """Run all health checks."""
    print("\n\033[1mDental AI Voice Agent — Health Check\033[0m\n")

    results = []

    # Check database
    results.append(await check_database())

    # Check HTTP services
    for name, url in SERVICES:
        results.append(await check_service(name, url))

    # Summary
    healthy = sum(results)
    total = len(results)
    print(f"\n  {healthy}/{total} services healthy")

    if healthy == total:
        print("\n  \033[32m\033[1mAll systems operational!\033[0m\n")
        sys.exit(0)
    else:
        print("\n  \033[31m\033[1mSome services are down.\033[0m")
        print("  Run 'docker compose logs' to investigate.\n")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
