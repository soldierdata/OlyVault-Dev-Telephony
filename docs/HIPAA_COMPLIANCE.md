# HIPAA Compliance Documentation

## Overview

This document describes how the Dental AI Voice Agent system protects Protected Health Information (PHI) in accordance with the Health Insurance Portability and Accountability Act (HIPAA). The system is designed with a local-first architecture: all AI processing happens on your premises, and PHI never leaves your local network except where strictly necessary for telephony.

This document is divided into two parts:
1. **Technical safeguards** built into the software.
2. **Administrative responsibilities** that the dental office must fulfill independently.

Both are required for HIPAA compliance. The software alone is not sufficient -- organizational policies, staff training, and physical security are equally necessary.

---

## Technical Safeguards Implemented

### 1. Data at Rest Encryption

All patient data is stored in a PostgreSQL database running inside a Docker container. The system supports full-disk encryption using LUKS (Linux Unified Key Setup) on the host volume.

- **LUKS encryption guide**: `db/encryption/setup_luks.sh` provides step-by-step instructions for encrypting the data partition.
- **PostgreSQL data volume** (`pg-data`) should reside on the encrypted partition.
- **Local calendar database** (`data/calendar.db`) is also stored on the host filesystem and should be covered by the same disk encryption.

When LUKS is configured, all data written to disk -- database files, Docker volumes, and local files -- is encrypted transparently. The server requires the LUKS passphrase at boot time.

### 2. Data in Transit Protection

All AI model communication happens over a Docker-internal bridge network (`dental-net`) that is not exposed to the internet:

- **STT (Whisper)**: Receives audio from the agent over the internal network. No external endpoint.
- **LLM (Ollama)**: Receives text prompts and returns responses over the internal network. No external endpoint.
- **TTS (Kokoro)**: Receives text and returns audio over the internal network. No external endpoint.
- **Database (PostgreSQL)**: Accessible only from the Docker network. No port exposed to the host.
- **Dashboard**: Bound to `127.0.0.1` (localhost) by default. Accessible only from the server machine itself.

The only services with external network access are the SIP telephony handler (required for phone calls) and the SMS sender (required for text confirmations).

### 3. PHI Sanitizer

The system includes a dedicated PHI sanitizer module (`agent/utils/phi_sanitizer.py`) that filters all outbound data. It operates using two complementary strategies:

**Allowlist approach**: Only explicitly approved fields can leave the network. The allowed external fields are:
- `appointment_date`
- `appointment_time`
- `practice_name`
- `practice_address`
- `practice_phone`
- `message_id`, `status`, `provider` (SMS provider, not healthcare provider), `error`, `type`

Any field not on this list is stripped entirely.

**Pattern-based detection**: The sanitizer uses regex patterns to detect and redact:
- Social Security Numbers (SSN)
- Dates of birth
- Email addresses
- Insurance ID numbers
- Tooth numbers

**Medical term detection**: A comprehensive list of dental and medical terms (cavity, filling, root canal, crown, extraction, abscess, gingivitis, periodontitis, toothache, infection, diagnosis, x-ray, and many more) is maintained. Any text containing these terms is flagged as PHI and blocked from external transmission.

If the sanitizer detects PHI in outbound content, it raises a `ValueError` with an explicit HIPAA violation warning, preventing the data from being sent.

### 4. SMS Safety

SMS messages are generated from pre-defined HIPAA-safe templates (`sms/templates.py`), not from free-form text. The available templates are:

- **Appointment confirmation**: Contains only practice name, date, time, address, and phone number.
- **Appointment cancellation**: Contains only practice name and phone number.
- **Appointment reminder**: Contains only practice name, date, time, and phone number.

Every SMS message passes through two layers of PHI validation before sending:
1. The template system enforces a strict structure that does not include fields for patient names, procedures, diagnoses, or any medical information.
2. The `sanitize_message()` function scans the final message text for PHI patterns, medical terms, insurance IDs, SSNs, and dates of birth. If any are detected, the message is blocked with a HIPAA violation error.

The SMS log table in the database intentionally does not store message content. It records only the recipient number, template name, provider, delivery status, and timestamp.

### 5. Audit Trail

Every database write is logged through PostgreSQL audit triggers. The `audit_trail` table records:

| Field | Description |
|-------|-------------|
| `table_name` | Which table was modified |
| `record_id` | The ID of the affected record |
| `action` | `INSERT`, `UPDATE`, or `DELETE` |
| `old_values` | Previous values (for updates and deletes) |
| `new_values` | New values (for inserts and updates) |
| `performed_by` | Who or what made the change (defaults to `system`) |
| `created_at` | Timestamp of the change |

Audit triggers are applied to all PHI-containing tables:
- `call_logs`
- `sms_log`
- `emergency_escalations`
- `callback_requests`

The audit trail is append-only. Records in `audit_trail` are never updated or deleted during normal operation.

### 6. Access Control

- **Dashboard authentication**: The admin dashboard requires username/password login. Credentials are set in the `.env` file and hashed in the database. The dashboard supports two roles: `admin` and `staff`.
- **Localhost binding**: The dashboard binds to `127.0.0.1` by default, making it accessible only from the server machine itself. To access it from another machine on the local network, the binding must be explicitly changed.
- **Database access**: PostgreSQL is only accessible from within the Docker network. It has no host-facing port.
- **No external API endpoints**: The agent, STT, TTS, and LLM services have no ports exposed outside the Docker network (except SIP, which is required for telephony).

### 7. Logging Hygiene

- **PHI is redacted from application logs**: The `sanitize_for_logging()` function in the PHI sanitizer strips or redacts PHI values from log entries while preserving the log structure for debugging.
- **Call transcripts are stored locally only**: Full conversation transcripts are stored in the PostgreSQL database, which stays on the local machine behind encryption.
- **No PHI in container logs**: Application logging uses redacted data so that Docker log output (`docker compose logs`) does not contain patient information.

---

## What Leaves the Local Network

The following data is transmitted to external services. This is the complete list:

| Data | Destination | Why |
|------|-------------|-----|
| Voice audio (SIP) | Telephony provider (Telnyx/Twilio) | Required to conduct the phone call. SIP audio must traverse the internet to reach the caller. |
| SMS messages | SMS provider (Telnyx/Twilio) | Required to send appointment confirmations. Content is limited to: practice name, date, time, address. **No PHI.** |

Nothing else leaves the network. Specifically:

- No data is sent to Ollama cloud services (the LLM runs locally).
- No data is sent to any speech recognition cloud service (Whisper runs locally).
- No data is sent to any TTS cloud service (Kokoro runs locally).
- No analytics, telemetry, or usage data is transmitted anywhere.

---

## What Stays Local

The following data never leaves your network:

- Patient names
- Patient phone numbers (stored in the local database; the telephony provider sees the number for call routing, which is unavoidable for phone service)
- Medical information, procedures, symptoms, diagnoses
- Call recordings and transcripts
- Insurance information (plan names, member IDs)
- Appointment details (procedure type, provider, notes)
- Conversation history and AI context
- Emergency escalation details

---

## Business Associate Agreements (BAAs)

Under HIPAA, a Business Associate Agreement is required with any vendor that handles, transmits, or has access to PHI on your behalf.

### BAA Required

| Vendor | Service | Why |
|--------|---------|-----|
| **Telnyx** or **Twilio** | Telephony (SIP) and SMS | These providers carry voice audio that may contain PHI (patients describe symptoms, give names, etc.). Both Telnyx and Twilio offer HIPAA-compliant plans with BAAs. Contact their sales teams to sign a BAA before going live. |

### BAA Not Required

| Component | Reason |
|-----------|--------|
| Ollama (LLM) | Runs entirely on your local server. No data leaves the machine. |
| Kokoro (TTS) | Runs entirely on your local server. No data leaves the machine. |
| faster-whisper (STT) | Runs entirely on your local server. No data leaves the machine. |
| PostgreSQL | Runs entirely on your local server in a Docker container. |

---

## Office Responsibilities (Not Covered by This Software)

HIPAA compliance requires both technical and administrative measures. The following responsibilities fall on the dental office, not the software:

### 1. Complete a HIPAA Risk Assessment

Conduct a formal risk assessment that identifies potential threats to PHI, evaluates the likelihood and impact of each threat, and documents the safeguards in place. This should be done before deploying the system and reviewed annually. The HHS Office for Civil Rights provides a Security Risk Assessment Tool at no cost.

### 2. Designate a HIPAA Privacy Officer

Appoint a staff member responsible for overseeing HIPAA compliance, handling patient complaints, and managing breach notification. This person should be familiar with this system and its data flows.

### 3. Develop and Maintain HIPAA Policies and Procedures

Create written policies covering:
- How PHI is collected, used, and disclosed
- Patient rights (access, amendment, accounting of disclosures)
- Minimum necessary standard (see below)
- Sanctions for policy violations

### 4. Staff Training

All staff who access the dashboard or manage the server must receive HIPAA training covering:
- What constitutes PHI
- How to use the dashboard without exposing PHI
- Proper handling of callback requests and emergency escalations
- What to do if a breach is suspected
- Physical security of the server

Training must be documented and conducted at hire and annually thereafter.

### 5. Incident Response Plan

Develop a written plan for responding to potential data breaches, including:
- How to identify a breach
- Immediate containment steps
- Investigation procedures
- Notification requirements (see Breach Notification below)
- Documentation and follow-up

### 6. Sign BAA with Telephony/SMS Provider

Before transmitting any patient calls through the system, execute a Business Associate Agreement with your Telnyx or Twilio account. Both providers offer HIPAA-eligible plans. Do not use a standard consumer account for production.

### 7. Physical Security of the Server

The machine running this software must be in a physically secure location:
- Locked server room or locked cabinet
- Restricted access (only authorized IT staff)
- Environmental controls (temperature, humidity, fire suppression)
- Logged entry/exit if feasible

### 8. Regular Security Audits

Review the following on a quarterly basis:
- Dashboard access logs (who logged in and when)
- Audit trail entries (what data was created, modified, or accessed)
- Server access logs (SSH logins, physical access)
- Software updates and security patches
- Container image updates

### 9. Maintain Access Logs

Keep records of:
- Who has dashboard login credentials
- Who has SSH or physical access to the server
- When credentials were last rotated
- When access was granted or revoked

### 10. Patient Notification Procedures

Maintain a process for informing patients that an AI system may handle their calls, in compliance with applicable state and federal regulations regarding automated call handling and recording.

---

## Minimum Necessary Standard

The HIPAA Minimum Necessary Standard requires that PHI use and disclosure be limited to the minimum amount needed to accomplish the intended purpose.

This system adheres to the standard as follows:

- **Data collection**: The AI agent collects only the information needed to schedule an appointment: patient name, phone number, whether they are new or existing, desired procedure, preferred date/time, and insurance (if offered voluntarily). It does not ask for SSN, date of birth, full medical history, or other unnecessary information.
- **Data storage**: Only information relevant to scheduling, emergency triage, and callback management is stored. No extraneous medical records are maintained.
- **Data transmission**: SMS confirmations contain only practice name, date, time, and address. No patient name, procedure, or medical information.
- **Data access**: The dashboard shows call logs and appointment information only to authenticated staff members.
- **Data retention**: Consider implementing a data retention policy that purges call logs and transcripts after a defined period (e.g., 7 years per state requirements, or sooner if not needed).

---

## Breach Notification

If a breach of unsecured PHI is discovered or suspected, HIPAA requires notification to affected individuals, the HHS Secretary, and in some cases, the media.

### Notification Timeline

| Audience | Deadline | Threshold |
|----------|----------|-----------|
| Affected individuals | Within 60 days of discovery | Any breach |
| HHS Secretary | Within 60 days of discovery (if 500+ individuals) or with annual log (if fewer than 500) | Any breach |
| Prominent media | Within 60 days of discovery | 500+ individuals in a single state or jurisdiction |

### What Constitutes a Breach

A breach is the unauthorized acquisition, access, use, or disclosure of PHI that compromises its security or privacy. Examples relevant to this system:

- Unauthorized person gains access to the server (physical or remote)
- Dashboard credentials are compromised
- Database backup is lost or stolen without encryption
- A software bug causes PHI to be included in SMS messages
- Server is accessed by malware or ransomware

### Breach Response Steps

1. **Contain**: Immediately isolate the affected system. Take the Docker containers offline if necessary (`docker compose down`).
2. **Assess**: Determine what data was exposed, how many individuals were affected, and whether the data was actually acquired or viewed.
3. **Document**: Record the date of discovery, nature of the breach, data involved, individuals affected, and remediation steps.
4. **Notify**: Follow the notification timeline above. Consult with legal counsel.
5. **Remediate**: Fix the vulnerability, rotate credentials, update access controls, and review security procedures.
6. **Review**: Update the risk assessment and policies to prevent recurrence.

---

## Audit Checklist

Use this checklist during quarterly security reviews and before initial deployment.

### Technical Controls

- [ ] Full-disk encryption (LUKS) is enabled on the server data volume
- [ ] PostgreSQL data volume resides on the encrypted partition
- [ ] Dashboard is bound to `127.0.0.1` (localhost only) or behind a VPN
- [ ] Dashboard login credentials are set (not using defaults)
- [ ] Dashboard password is strong (12+ characters, mixed case, numbers, symbols)
- [ ] All Docker containers are running (`docker compose ps` shows healthy status)
- [ ] Health check passes (`python scripts/health_check.py`)
- [ ] No PHI appears in Docker logs (`docker compose logs agent | grep -i` for patient names returns nothing)
- [ ] SMS messages contain only practice name, date, time, and address (test with `scripts/test_call.py`)
- [ ] PHI sanitizer is active (verify `phi_sanitizer.py` is imported in the agent pipeline)
- [ ] Audit triggers are active on all PHI tables (verify with `SELECT * FROM audit_trail LIMIT 5;`)
- [ ] Database backups are running and stored on encrypted media
- [ ] Server operating system is up to date with security patches
- [ ] Docker images are up to date

### Administrative Controls

- [ ] HIPAA Risk Assessment has been completed and is current (within 12 months)
- [ ] HIPAA Privacy Officer has been designated
- [ ] Written HIPAA policies and procedures exist and are current
- [ ] All staff with dashboard access have completed HIPAA training
- [ ] Training records are documented with dates and attendees
- [ ] BAA is signed with telephony/SMS provider (Telnyx or Twilio)
- [ ] Incident response plan is documented and staff know how to execute it
- [ ] Server is in a physically secure location with restricted access
- [ ] Access log is maintained (who has credentials, who has physical access)
- [ ] Data retention policy is defined and enforced
- [ ] Patient notification procedures are in place for AI call handling
- [ ] Sanctions policy exists for HIPAA violations by staff

### Ongoing Monitoring

- [ ] Review dashboard access logs monthly
- [ ] Review audit trail quarterly
- [ ] Rotate dashboard passwords quarterly
- [ ] Test backup restoration quarterly
- [ ] Review and update risk assessment annually
- [ ] Conduct staff HIPAA refresher training annually
- [ ] Review BAA with telephony provider annually
- [ ] Test incident response plan annually

---

## Disclaimer

This document describes the technical safeguards built into the Dental AI Voice Agent software and outlines the administrative responsibilities required for HIPAA compliance. It is not legal advice. Dental practices should consult with a qualified HIPAA compliance professional or attorney to ensure their overall compliance program meets all applicable federal and state requirements.

The software is provided under the MIT License without warranty. The authors are not responsible for HIPAA violations resulting from misconfiguration, failure to implement administrative safeguards, or use of the system in ways not described in this documentation.
