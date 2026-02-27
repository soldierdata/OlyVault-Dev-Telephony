# Dental AI Voice Agent

A HIPAA-compliant AI voice agent for dental offices that handles missed calls, books appointments, and sends confirmations. The entire system is self-hosted and local-first -- patient data never leaves your network.

When a patient calls and no one picks up, the AI agent answers, has a natural conversation, checks your schedule for open slots, books the appointment, and texts the patient a confirmation. If the caller describes a dental emergency, the system triages it and escalates to the on-call dentist.

---

## Features

- **AI-powered phone answering** for missed calls and after-hours inquiries
- **Natural conversation** that handles new patients, existing patients, rescheduling, insurance questions, and general inquiries
- **Appointment booking** with real-time schedule availability lookup
- **3 scheduling backend options**: Open Dental (direct DB), NexHealth (API), or a built-in local calendar
- **HIPAA-compliant by design**: all AI models run locally, PHI never leaves your network
- **SMS confirmations** sent via Telnyx or Twilio (content is PHI-safe -- no medical info in texts)
- **Emergency triage and escalation** with severity levels (urgent, same-day, next-day, ER referral)
- **Admin dashboard** for staff to view call logs, pending callbacks, emergency alerts, and system settings
- **Full audit trail** with immutable database logging of every action
- **Callback request queue** for cases the AI cannot resolve

---

## Hardware Requirements

| Spec | Minimum (CPU-only) | Recommended |
|------|-------------------|-------------|
| RAM | 8 GB | 16 GB |
| CPU | 4-core | 8-core |
| GPU | Not required | NVIDIA with 8 GB+ VRAM |
| Storage | 20 GB free | 50 GB+ SSD |
| Network | Stable internet for SIP/SMS | Dedicated static IP |

**Notes:**
- CPU-only mode works but responses will be slower (the LLM and speech models benefit greatly from GPU acceleration).
- A UPS (uninterruptible power supply) is strongly recommended for production deployments so the system stays online during power fluctuations.
- The system runs entirely in Docker containers, so Docker and Docker Compose must be installed.

---

## Quick Start

```bash
git clone <repo-url>
cd dental-ai-agent
chmod +x scripts/setup.sh
./scripts/setup.sh
```

The setup wizard will walk you through:
1. Creating your `.env` configuration file
2. Choosing your scheduling backend (Open Dental, NexHealth, or local calendar)
3. Entering your telephony/SMS credentials (Telnyx or Twilio)
4. Setting your practice name, address, office hours, and providers
5. Starting all Docker containers
6. Pulling the LLM model
7. Running a health check

---

## Manual Setup

If you prefer to configure everything by hand:

### 1. Create your environment file

```bash
cp .env.example .env
```

### 2. Edit `.env` with your settings

Open `.env` in a text editor and fill in:

- **Practice info**: `PRACTICE_NAME`, `PRACTICE_ADDRESS`, `PRACTICE_PHONE`, `OFFICE_HOURS`, `PROVIDERS`, `ACCEPTED_INSURANCE`, `SERVICES_OFFERED`
- **Scheduling backend**: Set `SCHEDULING_BACKEND` to `open_dental`, `nexhealth`, or `local_calendar`, then fill in the corresponding settings
- **Telephony**: Set `SIP_PROVIDER` to `telnyx` or `twilio` and enter your SIP credentials
- **SMS**: Set `SMS_PROVIDER` and `SMS_API_KEY`
- **Dashboard**: Set `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD`

### 3. Start the containers

```bash
docker compose up -d
```

This starts six services: the voice agent, speech-to-text (Whisper), text-to-speech (Kokoro), the LLM (Ollama), the database (PostgreSQL), and the admin dashboard.

### 4. Pull the LLM model

```bash
docker exec dental-ollama ollama pull llama3.1:8b-instruct-q5_K_M
```

This downloads the language model (~5 GB). It only needs to happen once.

### 5. Seed demo data (optional)

```bash
python scripts/seed_demo_schedule.py
```

Populates the local calendar with sample office hours and appointment slots for testing.

### 6. Open the dashboard

Navigate to [http://localhost:8080](http://localhost:8080) in your browser and log in with the credentials you set in `.env`.

---

## Architecture

All components run as Docker containers on a single machine, communicating over an isolated Docker bridge network (`dental-net`). No PHI-bearing traffic leaves the local network.

```
Incoming Call (SIP)
        |
        v
+-------------------+
|   Voice Agent     |  (Pipecat framework, Python)
|   dental-agent    |
+---+-------+-------+
    |       |       |
    v       v       v
+------+ +------+ +------+
| STT  | | LLM  | | TTS  |
|Whisper| |Ollama| |Kokoro|
+------+ +------+ +------+
    (faster-whisper)  (llama3.1:8b)
                |
                v
        +---------------+
        |  Tool Calls   |
        +---+---+---+---+
            |   |   |
            v   v   v
     Schedule  SMS  Emergency
     Backend  Sender Escalation
        |       |       |
        v       v       v
    +------+ +------+ +------+
    |  DB  | |Telnyx| | Logs |
    |Postgres| /Twilio|      |
    +------+ +------+ +------+
```

**Data flow for a typical call:**
1. Inbound SIP call arrives at the agent container.
2. Audio is streamed to the STT service (faster-whisper), which transcribes speech to text.
3. The transcript is sent to the LLM (Ollama running llama3.1), which decides what to say and which tools to call.
4. Tool calls (check schedule, book appointment, send SMS, escalate emergency) execute against the scheduling backend, SMS provider, and database.
5. The LLM response text is sent to the TTS service (Kokoro), which generates speech audio.
6. Audio is streamed back to the caller.
7. The entire interaction is logged in PostgreSQL with a full audit trail.

---

## Project Structure

```
dental-ai-agent/
|-- docker-compose.yml          # All service definitions
|-- .env.example                # Template for environment config
|-- .gitignore
|-- LICENSE
|
|-- agent/                      # Voice agent (main application)
|   |-- Dockerfile
|   |-- requirements.txt
|   |-- config.py               # App configuration loader
|   |-- main.py                 # Entry point
|   |-- pipeline.py             # STT -> LLM -> TTS pipeline (Pipecat)
|   |-- conversation.py         # Conversation state machine
|   |-- sip_handler.py          # SIP telephony handler
|   |-- prompts/
|   |   |-- system_prompt.py    # Main system prompt builder
|   |   |-- emergency_triage.py # Emergency detection prompts
|   |   |-- slot_negotiation.py # Appointment negotiation prompts
|   |-- tools/
|   |   |-- check_availability.py
|   |   |-- book_appointment.py
|   |   |-- send_confirmation.py
|   |   |-- escalate_emergency.py
|   |   |-- log_interaction.py
|   |-- utils/
|       |-- phi_sanitizer.py    # PHI detection and redaction
|       |-- audio_utils.py      # Audio format helpers
|       |-- validators.py       # Input validation
|
|-- stt/                        # Speech-to-text service (faster-whisper)
|   |-- Dockerfile
|   |-- requirements.txt
|   |-- config.py
|   |-- server.py
|
|-- tts/                        # Text-to-speech service (Kokoro)
|   |-- Dockerfile
|   |-- requirements.txt
|   |-- config.py
|   |-- server.py
|
|-- scheduling/                 # Scheduling backend abstraction
|   |-- base.py                 # Abstract base class
|   |-- factory.py              # Backend factory (selects implementation)
|   |-- models.py               # Shared data models
|   |-- open_dental.py          # Open Dental (MySQL) integration
|   |-- nexhealth.py            # NexHealth API integration
|   |-- local_calendar.py       # Built-in local calendar (SQLite)
|   |-- migrations/
|       |-- 001_create_tables.sql
|       |-- 002_seed_office_hours.sql
|
|-- sms/                        # SMS sender
|   |-- config.py
|   |-- templates.py            # HIPAA-safe message templates
|   |-- sender.py               # Telnyx/Twilio sender
|
|-- dashboard/                  # Admin web dashboard (FastAPI)
|   |-- Dockerfile
|   |-- requirements.txt
|   |-- app.py
|   |-- auth.py                 # Session-based authentication
|   |-- templates/
|   |   |-- login.html
|   |   |-- index.html          # Overview page
|   |   |-- call_log.html       # Call log with search
|   |   |-- settings.html       # System settings
|   |-- static/
|       |-- style.css
|       |-- app.js
|
|-- db/                         # Database
|   |-- init.sql                # Schema with audit triggers
|   |-- encryption/
|       |-- setup_luks.sh       # LUKS full-disk encryption guide
|
|-- scripts/                    # Utility scripts
|   |-- setup.sh                # Interactive setup wizard
|   |-- install_ollama.sh       # Ollama model installer
|   |-- health_check.py         # System health check
|   |-- seed_demo_schedule.py   # Demo data seeder
|   |-- test_call.py            # Simulated call tester
|   |-- test_stt.py             # STT service test
|   |-- test_tts.py             # TTS service test
|   |-- test_scheduling.py      # Scheduling backend test
|   |-- backup_db.sh            # Database backup script
|
|-- n8n/                        # Optional n8n workflow automation
|-- data/                       # Runtime data (local calendar DB, etc.)
|-- docs/                       # Documentation
    |-- HIPAA_COMPLIANCE.md     # HIPAA compliance guide
```

---

## Configuration

All configuration is controlled through the `.env` file. Key sections:

### Practice Information

| Variable | Description | Example |
|----------|-------------|---------|
| `PRACTICE_NAME` | Your dental practice name | `"Smile Dental"` |
| `PRACTICE_ADDRESS` | Full office address | `"123 Main St, Suite 100, Anytown, US 12345"` |
| `PRACTICE_PHONE` | Main office phone number | `"+15551234567"` |
| `OFFICE_HOURS` | JSON object of weekly hours | `{"monday":"8:00-17:00","saturday":"closed"}` |
| `PROVIDERS` | JSON array of dentists/hygienists | `["Dr. Smith","Dr. Jones","Sarah (Hygienist)"]` |
| `ACCEPTED_INSURANCE` | JSON array of insurance plans | `["Delta Dental","Cigna","Aetna"]` |
| `SERVICES_OFFERED` | JSON array of procedures | `["cleanings","exams","fillings","crowns"]` |
| `EMERGENCY_CONTACT` | On-call emergency number | `"+15559876543"` |

### Scheduling Backend

Set `SCHEDULING_BACKEND` to one of three options:

- **`local_calendar`** (default) -- Built-in calendar stored in a local SQLite database. No external dependencies. Good for getting started and for offices without practice management software.
- **`open_dental`** -- Connects directly to your Open Dental MySQL database. Set `OD_DB_HOST`, `OD_DB_PORT`, `OD_DB_USER`, `OD_DB_PASSWORD`, and `OD_DB_NAME`.
- **`nexhealth`** -- Connects to NexHealth via their API. Set `NEXHEALTH_API_KEY`, `NEXHEALTH_SUBDOMAIN`, and `NEXHEALTH_LOCATION_ID`.

### Telephony and SMS

| Variable | Description |
|----------|-------------|
| `SIP_PROVIDER` | `telnyx` or `twilio` |
| `SIP_USERNAME` | SIP authentication username |
| `SIP_PASSWORD` | SIP authentication password |
| `SIP_DOMAIN` | SIP server domain (e.g., `sip.telnyx.com`) |
| `SMS_PROVIDER` | `telnyx` or `twilio` |
| `SMS_API_KEY` | API key for your SMS provider |
| `SMS_FROM_NUMBER` | The phone number SMS messages are sent from |

### AI Models

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_MODEL` | `llama3.1:8b-instruct-q5_K_M` | LLM model for conversation |
| `WHISPER_MODEL` | `base.en` | Whisper model size for STT |
| `KOKORO_VOICE` | `af_default` | TTS voice selection |
| `KOKORO_SPEED` | `1.0` | TTS speech rate |

### Dashboard

| Variable | Default | Description |
|----------|---------|-------------|
| `DASHBOARD_HOST` | `127.0.0.1` | Bind address (keep localhost for security) |
| `DASHBOARD_PORT` | `8080` | Web dashboard port |
| `DASHBOARD_USERNAME` | `admin` | Login username |
| `DASHBOARD_PASSWORD` | (none) | Login password -- **you must set this** |

---

## Dashboard

The admin dashboard is a web interface at `http://localhost:8080` with three main pages:

### Overview (Home)

- Today's call statistics: total calls, appointments booked, escalations, callback requests, average call duration
- Pending callback requests with a button to mark each as completed
- Active emergency escalations with acknowledge/resolve actions
- Recent AI-booked appointments

### Call Log

- Searchable, paginated list of every AI-handled call
- Shows caller number, time, duration, reason, outcome, and summary
- Search by phone number, summary text, or call reason
- Click a call to see the full transcript

### Settings

- View current practice configuration (name, address, phone, hours)
- View active providers and scheduling backend
- Settings are read from the `.env` file; to change them, edit `.env` and restart the containers

---

## Testing

### Simulate a call

```bash
python scripts/test_call.py --scenario new_patient_cleaning
```

Available scenarios: `new_patient_cleaning`, `existing_patient_reschedule`, `emergency_toothache`, `insurance_question`, `after_hours`

### Run a health check

```bash
python scripts/health_check.py
```

Verifies that all services (agent, STT, TTS, Ollama, database, dashboard) are running and responding.

### Test individual services

```bash
python scripts/test_stt.py          # Test speech-to-text
python scripts/test_tts.py          # Test text-to-speech
python scripts/test_scheduling.py   # Test scheduling backend
```

---

## Backups

A database backup script is included:

```bash
./scripts/backup_db.sh
```

This creates a timestamped PostgreSQL dump. Schedule it with cron for automated daily backups. Store backups on an encrypted volume to maintain HIPAA compliance.

---

## Optional: n8n Workflow Automation

The system includes an optional n8n container for building custom workflows (e.g., daily summary emails, CRM integrations). To enable it:

```bash
docker compose --profile n8n up -d
```

The n8n interface is available at `http://localhost:5678`.

---

## Troubleshooting

See [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for common issues and solutions, including:

- Containers not starting
- Ollama model download failures
- SIP registration issues
- Audio quality problems
- Dashboard login issues
- Database connection errors

### Quick Diagnostics

```bash
# Check container status
docker compose ps

# View logs for a specific service
docker compose logs -f agent
docker compose logs -f stt
docker compose logs -f ollama

# Run a full health check
python scripts/health_check.py
```

---

## License

MIT License. See [LICENSE](LICENSE) for details.
