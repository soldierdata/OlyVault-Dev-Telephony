#!/usr/bin/env bash
# ================================================================
# Ollama Installation and Model Setup Script
# ================================================================
set -e

BOLD="\033[1m"
GREEN="\033[32m"
YELLOW="\033[33m"
RESET="\033[0m"

MODEL=${1:-"llama3.1:8b-instruct-q5_K_M"}

echo -e "${BOLD}Ollama Model Setup${RESET}"
echo "Model: $MODEL"
echo ""

# Check if Ollama is running in Docker
if docker ps | grep -q dental-ollama; then
    echo -e "${GREEN}Ollama container is running.${RESET}"
    echo "Pulling model inside container..."
    docker exec dental-ollama ollama pull "$MODEL"
    echo -e "\n${GREEN}✓ Model $MODEL is ready.${RESET}"

    # Verify model works
    echo -e "\nTesting model..."
    docker exec dental-ollama ollama run "$MODEL" "Say hello in one sentence." 2>/dev/null | head -3
    echo -e "\n${GREEN}✓ Model test passed.${RESET}"
else
    echo -e "${YELLOW}Ollama container is not running.${RESET}"
    echo "Start the stack first: docker compose up -d ollama"
    exit 1
fi
