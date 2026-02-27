# Production Deployment Guide

Step-by-step guide for deploying the dental AI voice agent in a production environment.

---

## Prerequisites

- Linux server (Ubuntu 22.04+ recommended)
- Docker Engine 24+ and Docker Compose v2
- 16GB+ RAM (32GB recommended)
- NVIDIA GPU with 8GB+ VRAM (optional but recommended)
- Static IP address or dynamic DNS
- UPS (uninterruptible power supply)
- Domain name (optional, for remote dashboard access via VPN)

## Server Setup

### 1. Install Docker
```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
```

### 2. Install NVIDIA Container Toolkit (if GPU)
```bash
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
```

### 3. Enable Full-Disk Encryption
See `db/encryption/setup_luks.sh` for LUKS encryption guide.

### 4. Configure Firewall
```bash
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 5060/udp  # SIP
sudo ufw allow 5060/tcp  # SIP
# Do NOT expose port 8080 (dashboard) externally
sudo ufw enable
```

## Application Deployment

### 1. Clone and Configure
```bash
git clone <repository-url> /opt/dental-agent
cd /opt/dental-agent
cp .env.example .env
nano .env  # Configure all settings
```

### 2. Build and Start
```bash
docker compose build
docker compose up -d
```

### 3. Pull LLM Model
```bash
docker exec dental-ollama ollama pull llama3.1:8b-instruct-q5_K_M
```

### 4. Initialize Database
The database is initialized automatically from `db/init.sql` on first startup.

### 5. Seed Demo Data (optional)
```bash
docker exec dental-agent python scripts/seed_demo_schedule.py
```

### 6. Verify
```bash
docker exec dental-agent python scripts/health_check.py
```

## SIP Provider Setup

### Telnyx
1. Create a Telnyx account and purchase a DID (phone number)
2. Create a SIP trunk (Connection) in the Telnyx portal
3. Note the SIP username, password, and domain
4. Point the DID to the SIP trunk
5. Configure your SIP trunk to forward calls to your server's IP

### Twilio
1. Create a Twilio account and purchase a phone number
2. Create a SIP domain in the Twilio console
3. Configure the phone number to route to the SIP domain
4. Note the SIP credentials

## Monitoring

### Log Monitoring
```bash
# Follow all logs
docker compose logs -f

# Follow specific service
docker compose logs -f agent
```

### Automated Health Checks
Add to crontab for regular monitoring:
```cron
*/5 * * * * cd /opt/dental-agent && python scripts/health_check.py >> /var/log/dental-agent-health.log 2>&1
```

### Database Backups
```cron
0 2 * * * cd /opt/dental-agent && BACKUP_ENCRYPTION_PASSWORD=your_password bash scripts/backup_db.sh >> /var/log/dental-backup.log 2>&1
```

## Security Hardening

1. **Change default passwords** in `.env`
2. **Restrict SSH access** to key-based authentication only
3. **Enable automatic security updates**: `sudo apt install unattended-upgrades`
4. **Dashboard access**: Keep bound to localhost; use SSH tunnel or VPN for remote access
5. **Regular updates**: `docker compose pull && docker compose up -d`
6. **Monitor logs** for unauthorized access attempts

## Updating

```bash
cd /opt/dental-agent
git pull
docker compose build --no-cache
docker compose up -d
```

## Disaster Recovery

1. Maintain encrypted backups (automated via cron)
2. Document the full deployment process
3. Keep a copy of the `.env` file in a secure location
4. Test backup restoration regularly
