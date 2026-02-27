"""Basic authentication for the admin dashboard.

Uses bcrypt-hashed passwords stored in the local PostgreSQL database.
Sessions are managed with signed cookies.
"""

import logging
import os
from datetime import datetime

import asyncpg
import bcrypt
from fastapi import Request, Response
from itsdangerous import URLSafeTimedSerializer

logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("DASHBOARD_SECRET_KEY", "dental-ai-dashboard-secret-change-me")
SESSION_COOKIE = "dental_session"
SESSION_MAX_AGE = 86400  # 24 hours

_serializer = URLSafeTimedSerializer(SECRET_KEY)


async def get_db_pool() -> asyncpg.Pool:
    """Get or create the database connection pool."""
    db_url = os.getenv("DB_URL", "postgresql://dental:dental@db:5432/dental_agent")
    return await asyncpg.create_pool(db_url, min_size=2, max_size=10)


async def create_admin_user(
    username: str, password: str, pool: asyncpg.Pool
) -> bool:
    """Create an admin user if one doesn't exist.

    Args:
        username: Admin username.
        password: Plain-text password to hash.
        pool: Database connection pool.

    Returns:
        True if user was created, False if already exists.
    """
    password_hash = bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")

    try:
        await pool.execute(
            """
            INSERT INTO dashboard_users (id, username, password_hash, display_name, role)
            VALUES (gen_random_uuid(), $1, $2, $3, 'admin')
            ON CONFLICT (username) DO NOTHING
            """,
            username,
            password_hash,
            username.title(),
        )
        return True
    except Exception as e:
        logger.error("Failed to create admin user: %s", e)
        return False


async def authenticate(
    username: str, password: str, pool: asyncpg.Pool
) -> dict | None:
    """Authenticate a user against the database.

    Args:
        username: Provided username.
        password: Provided password.
        pool: Database connection pool.

    Returns:
        User dict if authenticated, None otherwise.
    """
    row = await pool.fetchrow(
        "SELECT id, username, password_hash, display_name, role "
        "FROM dashboard_users WHERE username = $1 AND is_active = true",
        username,
    )

    if not row:
        return None

    if not bcrypt.checkpw(
        password.encode("utf-8"), row["password_hash"].encode("utf-8")
    ):
        return None

    # Update last login
    await pool.execute(
        "UPDATE dashboard_users SET last_login = $1 WHERE id = $2",
        datetime.now(),
        row["id"],
    )

    return {
        "id": str(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
    }


def create_session(response: Response, user: dict) -> None:
    """Create a signed session cookie.

    Args:
        response: FastAPI response to set cookie on.
        user: Authenticated user dict.
    """
    session_data = _serializer.dumps(
        {"user_id": user["id"], "username": user["username"]}
    )
    response.set_cookie(
        SESSION_COOKIE,
        session_data,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
    )


def get_current_user(request: Request) -> dict | None:
    """Extract the current user from the session cookie.

    Args:
        request: FastAPI request.

    Returns:
        User session dict or None if not authenticated.
    """
    session_cookie = request.cookies.get(SESSION_COOKIE)
    if not session_cookie:
        return None

    try:
        data = _serializer.loads(session_cookie, max_age=SESSION_MAX_AGE)
        return data
    except Exception:
        return None


def clear_session(response: Response) -> None:
    """Clear the session cookie (logout).

    Args:
        response: FastAPI response to clear cookie on.
    """
    response.delete_cookie(SESSION_COOKIE)
