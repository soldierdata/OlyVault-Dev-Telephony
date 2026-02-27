# Scheduling Backend Options

The dental AI voice agent supports three scheduling backends, selectable via the `SCHEDULING_BACKEND` environment variable.

## Comparison

| Feature | Open Dental | NexHealth | Local Calendar |
|---------|-------------|-----------|----------------|
| **Setup Complexity** | Medium | Easy | Easiest |
| **External Dependency** | MySQL/MariaDB | Cloud API | None |
| **Real-time Sync** | Direct DB | API polling | Self-contained |
| **Multi-location** | Via DB config | Built-in | Single office |
| **Cost** | Open Dental license | NexHealth subscription | Free |
| **Best For** | Existing OD users | Multi-system offices | New offices / demos |

---

## Option A: Open Dental Direct

**Best for**: Offices already using Open Dental practice management software.

### How It Works
Connects directly to Open Dental's MySQL/MariaDB database to read provider schedules and manage appointments. The agent reads from the `appointment`, `operatory`, `provider`, and `schedule` tables.

### Configuration
```env
SCHEDULING_BACKEND=open_dental
OD_DB_HOST=192.168.1.100
OD_DB_PORT=3306
OD_DB_USER=dental_agent
OD_DB_PASSWORD=secure_password
OD_DB_NAME=opendental
```

### Setup Steps
1. Create a dedicated MySQL user for the agent (read + write to appointment table)
2. Ensure the agent server can reach the Open Dental database (same network)
3. Configure firewall to allow MySQL connections from the agent server
4. Test connectivity before going live

### Limitations
- Requires network access to the Open Dental MySQL server
- Schema changes in Open Dental updates may require code updates
- No real-time notification of changes made in Open Dental UI

---

## Option B: NexHealth API

**Best for**: Offices using NexHealth for patient engagement, or multi-system environments.

### How It Works
Uses NexHealth's REST API to query availability and manage appointments. Handles rate limiting and pagination automatically.

### Configuration
```env
SCHEDULING_BACKEND=nexhealth
NEXHEALTH_API_KEY=your_api_key_here
NEXHEALTH_SUBDOMAIN=your_practice
NEXHEALTH_LOCATION_ID=loc_12345
```

### Setup Steps
1. Sign up for NexHealth and obtain API credentials
2. Configure the practice subdomain and location ID
3. Ensure the agent server has internet access for API calls
4. Note: NexHealth requires a BAA for HIPAA compliance

### Rate Limits
The agent handles rate limiting automatically with exponential backoff. Default limits are typically 100 requests/minute.

### Limitations
- Requires internet connectivity
- API rate limits may affect high-volume periods
- Requires NexHealth subscription
- Adds an external dependency (BAA required)

---

## Option C: Local Calendar

**Best for**: New offices, demos, testing, or offices without existing scheduling software.

### How It Works
Self-contained database (SQLite or PostgreSQL) with full appointment management. No external dependencies. Staff manage the schedule through the admin dashboard.

### Configuration
```env
SCHEDULING_BACKEND=local_calendar
LOCAL_DB_TYPE=sqlite
LOCAL_DB_PATH=./data/calendar.db
```

Or with PostgreSQL (shared with the main database):
```env
SCHEDULING_BACKEND=local_calendar
LOCAL_DB_TYPE=postgres
# Uses the main DB_URL connection
```

### Setup Steps
1. Set the environment variables above
2. Run the seed script to create demo data:
   ```bash
   python scripts/seed_demo_schedule.py
   ```
3. Manage providers and hours through the admin dashboard

### Features
- Full CRUD for providers, office hours, and blocked times
- Automatic slot generation based on office hours
- Conflict detection when booking
- No external dependencies

### Limitations
- Not synced with any external scheduling system
- Staff must manage availability manually or through the dashboard
- Single-office only

---

## Migrating Between Backends

### From Local Calendar to Open Dental
1. Export appointments from the local calendar
2. Import into Open Dental following their data migration guide
3. Update `SCHEDULING_BACKEND=open_dental` in `.env`
4. Configure database credentials
5. Restart services

### From Local Calendar to NexHealth
1. Set up NexHealth account and configure practice
2. Manually enter existing appointments in NexHealth
3. Update `SCHEDULING_BACKEND=nexhealth` in `.env`
4. Configure API credentials
5. Restart services

### General Migration Steps
1. Stop the agent: `docker compose stop agent`
2. Update `.env` with new backend settings
3. Start the agent: `docker compose start agent`
4. Run health check: `python scripts/health_check.py`
5. Test with a simulated call: `python scripts/test_call.py`
