#!/usr/bin/env bash
# ================================================================
# Dental AI Voice Agent — Interactive Setup Script
# ================================================================
# This script guides you through configuring and launching the
# dental AI voice agent system.
# ================================================================

set -e

BOLD="\033[1m"
GREEN="\033[32m"
YELLOW="\033[33m"
RED="\033[31m"
BLUE="\033[34m"
RESET="\033[0m"

echo -e "${BOLD}${BLUE}"
echo "╔══════════════════════════════════════════════╗"
echo "║   Dental AI Voice Agent — Setup Wizard       ║"
echo "╚══════════════════════════════════════════════╝"
echo -e "${RESET}"

# ── Prerequisites Check ─────────────────────────────────────────

echo -e "${BOLD}Checking prerequisites...${RESET}"

check_command() {
    if command -v "$1" &> /dev/null; then
        echo -e "  ${GREEN}✓${RESET} $1 found"
        return 0
    else
        echo -e "  ${RED}✗${RESET} $1 not found"
        return 1
    fi
}

MISSING=0
check_command docker || MISSING=1
check_command docker-compose || check_command "docker compose" || MISSING=1

if [ $MISSING -eq 1 ]; then
    echo -e "\n${RED}Missing required tools. Please install Docker and Docker Compose first.${RESET}"
    echo "Visit: https://docs.docker.com/get-docker/"
    exit 1
fi

# ── Hardware Detection ───────────────────────────────────────────

echo -e "\n${BOLD}Detecting hardware...${RESET}"

TOTAL_RAM=$(free -g 2>/dev/null | awk '/^Mem:/{print $2}' || echo "unknown")
CPU_CORES=$(nproc 2>/dev/null || echo "unknown")
HAS_GPU=false
GPU_VRAM="0"

if command -v nvidia-smi &> /dev/null; then
    HAS_GPU=true
    GPU_VRAM=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 || echo "0")
    echo -e "  ${GREEN}✓${RESET} NVIDIA GPU detected (${GPU_VRAM}MB VRAM)"
else
    echo -e "  ${YELLOW}!${RESET} No NVIDIA GPU detected (CPU mode)"
fi

echo "  RAM: ${TOTAL_RAM}GB | CPU Cores: ${CPU_CORES}"

# Recommend Whisper model based on hardware
RECOMMENDED_WHISPER="base.en"
if [ "$HAS_GPU" = true ] && [ "$GPU_VRAM" -gt 4000 ] 2>/dev/null; then
    RECOMMENDED_WHISPER="medium.en"
elif [ "$TOTAL_RAM" != "unknown" ] && [ "$TOTAL_RAM" -ge 16 ] 2>/dev/null; then
    RECOMMENDED_WHISPER="small.en"
fi

echo -e "  Recommended Whisper model: ${BOLD}${RECOMMENDED_WHISPER}${RESET}"

# ── Practice Configuration ───────────────────────────────────────

echo -e "\n${BOLD}${BLUE}Practice Configuration${RESET}"
echo "Enter your dental practice details:"

read -p "  Practice Name [Smile Dental]: " PRACTICE_NAME
PRACTICE_NAME=${PRACTICE_NAME:-"Smile Dental"}

read -p "  Address [123 Main St, Suite 100, Anytown, US 12345]: " PRACTICE_ADDRESS
PRACTICE_ADDRESS=${PRACTICE_ADDRESS:-"123 Main St, Suite 100, Anytown, US 12345"}

read -p "  Phone Number [+15551234567]: " PRACTICE_PHONE
PRACTICE_PHONE=${PRACTICE_PHONE:-"+15551234567"}

read -p "  Emergency Contact Number [+15559876543]: " EMERGENCY_CONTACT
EMERGENCY_CONTACT=${EMERGENCY_CONTACT:-"+15559876543"}

# Office Hours
echo -e "\n  ${BOLD}Office Hours${RESET} (format: HH:MM-HH:MM or 'closed')"
read -p "    Monday [8:00-17:00]: " MON; MON=${MON:-"8:00-17:00"}
read -p "    Tuesday [8:00-17:00]: " TUE; TUE=${TUE:-"8:00-17:00"}
read -p "    Wednesday [8:00-17:00]: " WED; WED=${WED:-"8:00-17:00"}
read -p "    Thursday [8:00-17:00]: " THU; THU=${THU:-"8:00-17:00"}
read -p "    Friday [8:00-14:00]: " FRI; FRI=${FRI:-"8:00-14:00"}
read -p "    Saturday [closed]: " SAT; SAT=${SAT:-"closed"}
read -p "    Sunday [closed]: " SUN; SUN=${SUN:-"closed"}

OFFICE_HOURS="{\"monday\":\"$MON\",\"tuesday\":\"$TUE\",\"wednesday\":\"$WED\",\"thursday\":\"$THU\",\"friday\":\"$FRI\",\"saturday\":\"$SAT\",\"sunday\":\"$SUN\"}"

# Providers
echo -e "\n  Enter provider names (comma-separated):"
read -p "    Providers [Dr. Smith,Dr. Jones,Sarah (Hygienist),Mike (Hygienist)]: " PROVIDERS_RAW
PROVIDERS_RAW=${PROVIDERS_RAW:-"Dr. Smith,Dr. Jones,Sarah (Hygienist),Mike (Hygienist)"}
IFS=',' read -ra PROV_ARR <<< "$PROVIDERS_RAW"
PROVIDERS="["
for i in "${!PROV_ARR[@]}"; do
    PROV=$(echo "${PROV_ARR[$i]}" | xargs)
    PROVIDERS+="\"$PROV\""
    if [ $i -lt $((${#PROV_ARR[@]} - 1)) ]; then PROVIDERS+=","; fi
done
PROVIDERS+="]"

# ── Scheduling Backend ───────────────────────────────────────────

echo -e "\n${BOLD}${BLUE}Scheduling Backend${RESET}"
echo "  A) Open Dental (direct MySQL connection)"
echo "  B) NexHealth (REST API)"
echo "  C) Local Calendar (self-contained, recommended for getting started)"
read -p "  Choose [C]: " SCHED_CHOICE
SCHED_CHOICE=${SCHED_CHOICE:-C}

case ${SCHED_CHOICE^^} in
    A)
        SCHEDULING_BACKEND="open_dental"
        read -p "  Open Dental DB Host [localhost]: " OD_DB_HOST; OD_DB_HOST=${OD_DB_HOST:-localhost}
        read -p "  Open Dental DB Port [3306]: " OD_DB_PORT; OD_DB_PORT=${OD_DB_PORT:-3306}
        read -p "  Open Dental DB User: " OD_DB_USER
        read -sp "  Open Dental DB Password: " OD_DB_PASSWORD; echo
        read -p "  Open Dental DB Name [opendental]: " OD_DB_NAME; OD_DB_NAME=${OD_DB_NAME:-opendental}
        ;;
    B)
        SCHEDULING_BACKEND="nexhealth"
        read -p "  NexHealth API Key: " NEXHEALTH_API_KEY
        read -p "  NexHealth Subdomain: " NEXHEALTH_SUBDOMAIN
        read -p "  NexHealth Location ID: " NEXHEALTH_LOCATION_ID
        ;;
    *)
        SCHEDULING_BACKEND="local_calendar"
        ;;
esac

# ── SMS Provider ─────────────────────────────────────────────────

echo -e "\n${BOLD}${BLUE}SMS Provider${RESET}"
echo "  1) Telnyx"
echo "  2) Twilio"
read -p "  Choose [1]: " SMS_CHOICE
SMS_CHOICE=${SMS_CHOICE:-1}

if [ "$SMS_CHOICE" = "2" ]; then
    SMS_PROVIDER="twilio"
    read -p "  Twilio Account SID: " TWILIO_ACCOUNT_SID
    read -sp "  Twilio Auth Token: " TWILIO_AUTH_TOKEN; echo
    read -p "  SMS From Number [+15551234567]: " SMS_FROM_NUMBER
    SMS_FROM_NUMBER=${SMS_FROM_NUMBER:-"+15551234567"}
    SMS_API_KEY=""
else
    SMS_PROVIDER="telnyx"
    read -p "  Telnyx API Key: " SMS_API_KEY
    read -p "  SMS From Number [+15551234567]: " SMS_FROM_NUMBER
    SMS_FROM_NUMBER=${SMS_FROM_NUMBER:-"+15551234567"}
    TWILIO_ACCOUNT_SID=""
    TWILIO_AUTH_TOKEN=""
fi

# ── SIP Provider ─────────────────────────────────────────────────

echo -e "\n${BOLD}${BLUE}SIP Provider${RESET}"
echo "  1) Telnyx"
echo "  2) Twilio"
read -p "  Choose [1]: " SIP_CHOICE
SIP_CHOICE=${SIP_CHOICE:-1}

if [ "$SIP_CHOICE" = "2" ]; then
    SIP_PROVIDER="twilio"
    SIP_DOMAIN="sip.twilio.com"
else
    SIP_PROVIDER="telnyx"
    SIP_DOMAIN="sip.telnyx.com"
fi
read -p "  SIP Username: " SIP_USERNAME
read -sp "  SIP Password: " SIP_PASSWORD; echo

# ── Dashboard ────────────────────────────────────────────────────

echo -e "\n${BOLD}${BLUE}Admin Dashboard${RESET}"
read -p "  Dashboard Username [admin]: " DASHBOARD_USERNAME
DASHBOARD_USERNAME=${DASHBOARD_USERNAME:-admin}
read -sp "  Dashboard Password: " DASHBOARD_PASSWORD; echo

# ── AI Model ─────────────────────────────────────────────────────

echo -e "\n${BOLD}${BLUE}AI Model Configuration${RESET}"
read -p "  Whisper Model [$RECOMMENDED_WHISPER]: " WHISPER_MODEL
WHISPER_MODEL=${WHISPER_MODEL:-$RECOMMENDED_WHISPER}
read -p "  Ollama Model [llama3.1:8b-instruct-q5_K_M]: " OLLAMA_MODEL
OLLAMA_MODEL=${OLLAMA_MODEL:-"llama3.1:8b-instruct-q5_K_M"}

# ── Generate .env ────────────────────────────────────────────────

echo -e "\n${BOLD}Generating .env file...${RESET}"

cat > .env << ENVEOF
# === Practice Configuration ===
PRACTICE_NAME="${PRACTICE_NAME}"
PRACTICE_ADDRESS="${PRACTICE_ADDRESS}"
PRACTICE_PHONE="${PRACTICE_PHONE}"
OFFICE_HOURS='${OFFICE_HOURS}'
PROVIDERS='${PROVIDERS}'
ACCEPTED_INSURANCE='["Delta Dental","Cigna","Aetna","MetLife","Guardian","BlueCross"]'
SERVICES_OFFERED='["cleanings","exams","fillings","crowns","root canals","extractions","whitening","implants","orthodontics"]'
EMERGENCY_CONTACT="${EMERGENCY_CONTACT}"

# === Scheduling Backend ===
SCHEDULING_BACKEND=${SCHEDULING_BACKEND}
OD_DB_HOST=${OD_DB_HOST:-localhost}
OD_DB_PORT=${OD_DB_PORT:-3306}
OD_DB_USER=${OD_DB_USER:-}
OD_DB_PASSWORD=${OD_DB_PASSWORD:-}
OD_DB_NAME=${OD_DB_NAME:-opendental}
NEXHEALTH_API_KEY=${NEXHEALTH_API_KEY:-}
NEXHEALTH_SUBDOMAIN=${NEXHEALTH_SUBDOMAIN:-}
NEXHEALTH_LOCATION_ID=${NEXHEALTH_LOCATION_ID:-}
LOCAL_DB_TYPE=sqlite
LOCAL_DB_PATH=./data/calendar.db

# === Telephony (SIP) ===
SIP_PROVIDER=${SIP_PROVIDER}
SIP_USERNAME=${SIP_USERNAME}
SIP_PASSWORD=${SIP_PASSWORD}
SIP_DOMAIN=${SIP_DOMAIN}
SIP_PORT=5060

# === SMS ===
SMS_PROVIDER=${SMS_PROVIDER}
SMS_API_KEY=${SMS_API_KEY}
SMS_FROM_NUMBER="${SMS_FROM_NUMBER}"
TWILIO_ACCOUNT_SID=${TWILIO_ACCOUNT_SID:-}
TWILIO_AUTH_TOKEN=${TWILIO_AUTH_TOKEN:-}

# === AI Models ===
OLLAMA_MODEL=${OLLAMA_MODEL}
OLLAMA_HOST=http://ollama:11434
WHISPER_MODEL=${WHISPER_MODEL}
KOKORO_VOICE=af_default
KOKORO_SPEED=1.0

# === Dashboard ===
DASHBOARD_HOST=127.0.0.1
DASHBOARD_PORT=8080
DASHBOARD_USERNAME=${DASHBOARD_USERNAME}
DASHBOARD_PASSWORD=${DASHBOARD_PASSWORD}

# === Logging ===
LOG_LEVEL=INFO
DB_URL=postgresql://dental:dental@db:5432/dental_agent
ENVEOF

echo -e "  ${GREEN}✓${RESET} .env file created"

# ── Build and Start ──────────────────────────────────────────────

echo -e "\n${BOLD}Building and starting services...${RESET}"
echo "This may take several minutes on first run."

docker compose build --no-cache 2>&1 | tail -5
docker compose up -d

echo -e "\n${BOLD}Pulling Ollama model...${RESET}"
echo "This will download the LLM (may take 10+ minutes)."
docker exec dental-ollama ollama pull "$OLLAMA_MODEL" 2>&1 | tail -3

# ── Health Checks ────────────────────────────────────────────────

echo -e "\n${BOLD}Running health checks...${RESET}"
sleep 10

check_service() {
    local name=$1
    local url=$2
    if curl -sf "$url" > /dev/null 2>&1; then
        echo -e "  ${GREEN}✓${RESET} $name is healthy"
    else
        echo -e "  ${RED}✗${RESET} $name is not responding"
    fi
}

check_service "Database" "localhost:5432"
check_service "STT Service" "http://localhost:8001/health"
check_service "TTS Service" "http://localhost:8002/health"
check_service "Dashboard" "http://localhost:8080/health"

# ── Done ─────────────────────────────────────────────────────────

echo -e "\n${BOLD}${GREEN}Setup complete!${RESET}"
echo -e "\n  Dashboard: ${BOLD}http://localhost:8080${RESET}"
echo -e "  Username:  ${BOLD}${DASHBOARD_USERNAME}${RESET}"
echo ""
echo "  To view logs:  docker compose logs -f"
echo "  To stop:       docker compose down"
echo ""

read -p "Would you like to run a test call? [y/N]: " TEST_CALL
if [[ ${TEST_CALL,,} = "y" ]]; then
    echo -e "\n${BOLD}Running test call simulation...${RESET}"
    python scripts/test_call.py --scenario new_patient_cleaning
fi
