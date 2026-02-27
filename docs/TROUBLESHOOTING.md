# Troubleshooting Guide

Common issues and fixes for the dental AI voice agent system.

---

## Service Won't Start

### All services failing
```bash
# Check Docker is running
docker info

# View all service logs
docker compose logs

# Restart everything
docker compose down && docker compose up -d
```

### Database not starting
```bash
# Check PostgreSQL logs
docker compose logs db

# Common fix: permission issues on volume
docker compose down -v  # WARNING: destroys data
docker compose up -d
```

### Ollama out of memory (OOM)
The LLM model may be too large for available RAM/VRAM.

```bash
# Check memory usage
docker stats dental-ollama

# Switch to a smaller model
# In .env, change:
OLLAMA_MODEL=llama3.2:3b-instruct-q4_K_M

# Pull the new model
docker exec dental-ollama ollama pull llama3.2:3b-instruct-q4_K_M
docker compose restart agent
```

---

## Audio Quality Issues

### Caller can't hear the agent
1. Check TTS service is healthy: `curl http://localhost:8002/health`
2. Check audio format: TTS outputs 24kHz, telephony needs 8kHz mu-law
3. Review SIP connection: `docker compose logs agent | grep SIP`

### Agent can't understand caller
1. Check STT service: `curl http://localhost:8001/health`
2. Try a larger Whisper model for better accuracy:
   ```env
   WHISPER_MODEL=small.en  # or medium.en
   ```
3. Check for audio encoding issues in SIP stream
4. Ensure VAD (Voice Activity Detection) is enabled in STT config

### High latency (slow responses)
Target: < 1.5 seconds response time.

1. **STT latency**: Switch to `base.en` model (fastest)
2. **LLM latency**: Use a smaller quantized model
3. **TTS latency**: Ensure Kokoro is using CPU efficiently
4. **GPU acceleration**: Install NVIDIA drivers and enable GPU in docker-compose.yml
5. **Network latency**: Ensure all services are on the same Docker network

```bash
# Profile each service
time curl -X POST http://localhost:8001/transcribe -F file=@test.wav
time curl -X POST http://localhost:8002/synthesize -d '{"text":"Hello"}'
time curl http://localhost:11434/api/generate -d '{"model":"llama3.1:8b-instruct-q5_K_M","prompt":"Hi"}'
```

---

## SIP Registration Failures

### "401 Unauthorized" from Telnyx/Twilio
1. Verify SIP credentials in `.env`
2. Check SIP domain is correct
3. Ensure the SIP trunk is configured in your Telnyx/Twilio dashboard
4. Check firewall allows UDP port 5060

### No inbound calls received
1. Verify your DID/phone number is pointed to the SIP trunk
2. Check firewall: `sudo ufw allow 5060/udp`
3. Test SIP connectivity: `docker compose logs agent | grep SIP`
4. Verify WebSocket port is accessible

---

## Scheduling Issues

### "No available slots" when slots should exist
1. Check if office hours are configured:
   ```bash
   python scripts/test_scheduling.py
   ```
2. Verify the correct backend is selected in `.env`
3. For local calendar: run the seed script
   ```bash
   python scripts/seed_demo_schedule.py
   ```
4. Check if slots are blocked by existing appointments or blocked times

### Open Dental connection failed
1. Verify MySQL is accessible from the Docker network
2. Test connection: `docker exec dental-agent python -c "import aiomysql; print('OK')"`
3. Check credentials and database name
4. Ensure the MySQL user has SELECT and INSERT permissions

### NexHealth API errors
1. Verify API key is valid
2. Check subdomain and location ID
3. Review rate limits (check for 429 responses in logs)

---

## Dashboard Issues

### Can't access dashboard
1. Dashboard binds to localhost by default: `http://127.0.0.1:8080`
2. Check the service is running: `docker compose ps dashboard`
3. Check logs: `docker compose logs dashboard`

### Login not working
1. Verify credentials in `.env` (DASHBOARD_USERNAME, DASHBOARD_PASSWORD)
2. The password is set on first startup — if you change it, you may need to reset:
   ```bash
   docker exec dental-db psql -U dental dental_agent -c "DELETE FROM dashboard_users;"
   docker compose restart dashboard
   ```

---

## SMS Issues

### Confirmation texts not sending
1. Check SMS provider credentials in `.env`
2. Verify the from-number is registered with your SMS provider
3. Check SMS logs: `docker compose logs agent | grep SMS`
4. Test SMS independently using the Telnyx/Twilio dashboard

### "HIPAA VIOLATION" error in SMS
This means the message template contains PHI. The system is working correctly by blocking it. Check what data is being passed to the SMS template.

---

## GPU Issues

### GPU not detected
```bash
# Check NVIDIA driver
nvidia-smi

# Check Docker GPU support
docker run --rm --gpus all nvidia/cuda:12.0-base nvidia-smi

# Install NVIDIA Container Toolkit
# https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html
```

### GPU out of memory
```bash
# Check GPU memory usage
nvidia-smi

# Reduce model sizes or run some services on CPU
# Edit docker-compose.yml to remove GPU reservation from stt or tts service
```

---

## Useful Commands

```bash
# View all service statuses
docker compose ps

# View logs for specific service
docker compose logs -f agent
docker compose logs -f stt
docker compose logs -f tts
docker compose logs -f ollama

# Restart a single service
docker compose restart agent

# Run health check
python scripts/health_check.py

# Test individual components
python scripts/test_stt.py
python scripts/test_tts.py
python scripts/test_scheduling.py
python scripts/test_call.py --scenario new_patient_cleaning

# Backup database
bash scripts/backup_db.sh

# Shell into a container
docker exec -it dental-agent bash
docker exec -it dental-db psql -U dental dental_agent
```
