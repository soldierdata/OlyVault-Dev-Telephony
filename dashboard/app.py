"""Admin dashboard web application.

Local-only web interface for dental office staff to view AI-booked
appointments, call logs, and manage settings.
"""

import logging
import os
import sys
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from typing import AsyncGenerator

import asyncpg
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from auth import (
    authenticate,
    clear_session,
    create_admin_user,
    create_session,
    get_current_user,
)

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [DASHBOARD] %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

# Database pool
_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    """Get or create the database connection pool."""
    global _pool
    if _pool is None:
        db_url = os.getenv("DB_URL", "postgresql://dental:dental@db:5432/dental_agent")
        _pool = await asyncpg.create_pool(db_url, min_size=2, max_size=10)
    return _pool


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize database pool and create default admin user."""
    pool = await get_pool()

    # Create default admin user
    username = os.getenv("DASHBOARD_USERNAME", "admin")
    password = os.getenv("DASHBOARD_PASSWORD", "admin")
    if password:
        await create_admin_user(username, password, pool)
        logger.info("Admin user '%s' ready", username)

    yield

    if _pool:
        await _pool.close()


app = FastAPI(
    title="Dental AI Dashboard",
    version="1.0.0",
    lifespan=lifespan,
)

# Static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# ── Auth Middleware ───────────────────────────────────────────────


def require_auth(request: Request) -> dict | None:
    """Check if user is authenticated. Returns user or None."""
    return get_current_user(request)


# ── Health Check ─────────────────────────────────────────────────


@app.get("/health")
async def health() -> JSONResponse:
    """Health check endpoint."""
    try:
        pool = await get_pool()
        await pool.fetchval("SELECT 1")
        return JSONResponse({"status": "healthy"})
    except Exception as e:
        return JSONResponse({"status": "unhealthy", "error": str(e)}, status_code=503)


# ── Login / Logout ───────────────────────────────────────────────


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render the login page."""
    user = require_auth(request)
    if user:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": ""})


@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    """Process login form."""
    pool = await get_pool()
    user = await authenticate(username, password, pool)

    if not user:
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Invalid username or password"},
        )

    response = RedirectResponse("/", status_code=302)
    create_session(response, user)
    return response


@app.get("/logout")
async def logout():
    """Log out and redirect to login page."""
    response = RedirectResponse("/login", status_code=302)
    clear_session(response)
    return response


# ── Dashboard Pages ──────────────────────────────────────────────


@app.get("/", response_class=HTMLResponse)
async def overview(request: Request):
    """Overview page: today's AI-booked appointments, stats."""
    user = require_auth(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    pool = await get_pool()
    today = date.today()
    tomorrow = today + timedelta(days=1)

    # Today's call stats
    call_stats = await pool.fetchrow(
        """
        SELECT
            COUNT(*) as total_calls,
            COUNT(*) FILTER (WHERE outcome = 'booked') as booked,
            COUNT(*) FILTER (WHERE outcome = 'escalated') as escalated,
            COUNT(*) FILTER (WHERE outcome = 'callback_requested') as callbacks,
            COALESCE(AVG(duration_seconds), 0) as avg_duration
        FROM call_logs
        WHERE call_start >= $1 AND call_start < $2
        """,
        datetime.combine(today, datetime.min.time()),
        datetime.combine(tomorrow, datetime.min.time()),
    )

    # Pending callbacks
    pending_callbacks = await pool.fetch(
        "SELECT * FROM callback_requests WHERE status = 'pending' ORDER BY created_at DESC LIMIT 10"
    )

    # Pending emergencies
    pending_emergencies = await pool.fetch(
        "SELECT * FROM emergency_escalations WHERE status = 'pending' ORDER BY created_at DESC LIMIT 10"
    )

    # Recent bookings (last 24h)
    recent_bookings = await pool.fetch(
        """
        SELECT * FROM call_logs
        WHERE outcome = 'booked' AND call_start >= $1
        ORDER BY call_start DESC LIMIT 20
        """,
        datetime.combine(today, datetime.min.time()),
    )

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "user": user,
            "stats": dict(call_stats) if call_stats else {},
            "callbacks": [dict(r) for r in pending_callbacks],
            "emergencies": [dict(r) for r in pending_emergencies],
            "bookings": [dict(r) for r in recent_bookings],
            "today": today.strftime("%A, %B %d, %Y"),
        },
    )


@app.get("/calls", response_class=HTMLResponse)
async def call_log(request: Request, page: int = 1, search: str = ""):
    """Call log page: searchable list of all AI-handled calls."""
    user = require_auth(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    pool = await get_pool()
    per_page = 25
    offset = (page - 1) * per_page

    if search:
        calls = await pool.fetch(
            """
            SELECT * FROM call_logs
            WHERE caller_number ILIKE $1 OR summary ILIKE $1 OR call_reason ILIKE $1
            ORDER BY call_start DESC
            LIMIT $2 OFFSET $3
            """,
            f"%{search}%",
            per_page,
            offset,
        )
        total = await pool.fetchval(
            """
            SELECT COUNT(*) FROM call_logs
            WHERE caller_number ILIKE $1 OR summary ILIKE $1 OR call_reason ILIKE $1
            """,
            f"%{search}%",
        )
    else:
        calls = await pool.fetch(
            "SELECT * FROM call_logs ORDER BY call_start DESC LIMIT $1 OFFSET $2",
            per_page,
            offset,
        )
        total = await pool.fetchval("SELECT COUNT(*) FROM call_logs")

    total_pages = max(1, (total + per_page - 1) // per_page)

    return templates.TemplateResponse(
        "call_log.html",
        {
            "request": request,
            "user": user,
            "calls": [dict(r) for r in calls],
            "page": page,
            "total_pages": total_pages,
            "search": search,
        },
    )


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """Settings page: office hours, providers, agent configuration."""
    user = require_auth(request)
    if not user:
        return RedirectResponse("/login", status_code=302)

    return templates.TemplateResponse(
        "settings.html",
        {
            "request": request,
            "user": user,
            "practice_name": os.getenv("PRACTICE_NAME", ""),
            "practice_address": os.getenv("PRACTICE_ADDRESS", ""),
            "practice_phone": os.getenv("PRACTICE_PHONE", ""),
            "office_hours": os.getenv("OFFICE_HOURS", "{}"),
            "providers": os.getenv("PROVIDERS", "[]"),
            "scheduling_backend": os.getenv("SCHEDULING_BACKEND", "local_calendar"),
        },
    )


# ── API Endpoints ────────────────────────────────────────────────


@app.post("/api/callbacks/{callback_id}/complete")
async def complete_callback(request: Request, callback_id: str):
    """Mark a callback request as completed."""
    user = require_auth(request)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    pool = await get_pool()
    await pool.execute(
        "UPDATE callback_requests SET status = 'completed', completed_by = $1, completed_at = $2 WHERE id = $3",
        user["username"],
        datetime.now(),
        callback_id,
    )
    return JSONResponse({"success": True})


@app.post("/api/emergencies/{escalation_id}/acknowledge")
async def acknowledge_emergency(request: Request, escalation_id: str):
    """Acknowledge an emergency escalation."""
    user = require_auth(request)
    if not user:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    pool = await get_pool()
    await pool.execute(
        "UPDATE emergency_escalations SET status = 'acknowledged', acknowledged_by = $1, acknowledged_at = $2 WHERE id = $3",
        user["username"],
        datetime.now(),
        escalation_id,
    )
    return JSONResponse({"success": True})


if __name__ == "__main__":
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "8080"))
    uvicorn.run("app:app", host="0.0.0.0", port=8080, log_level="info")
