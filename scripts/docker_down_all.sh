#!/usr/bin/env bash
set -euo pipefail

# One-command shutdown for the full stack (Ollama + API + Frontend)
# Usage: ./scripts/docker_down_all.sh

if ! docker info >/dev/null 2>&1; then
  echo "Docker daemon not available. Start Docker Desktop and try again."
  exit 1
fi

echo "Stopping full stack (API + Frontend + MockSite + Crawler + Observability)…"
docker compose down

# If we started a background host Ollama, stop it gracefully
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="${REPO_ROOT}/.ollama_server.pid"

if [[ -f "${PID_FILE}" ]]; then
  OLLAMA_PID="$(cat "${PID_FILE}" || true)"
  if [[ -n "${OLLAMA_PID}" ]] && ps -p "${OLLAMA_PID}" >/dev/null 2>&1; then
    echo "Stopping background Ollama process (pid ${OLLAMA_PID})…"
    kill "${OLLAMA_PID}" 2>/dev/null || true
    # Give it a moment to shut down
    sleep 1
    if ps -p "${OLLAMA_PID}" >/dev/null 2>&1; then
      echo "Ollama did not exit; sending SIGKILL"
      kill -9 "${OLLAMA_PID}" 2>/dev/null || true
    fi
  fi
  rm -f "${PID_FILE}"
else
  echo "Note: Not stopping Ollama on host (we didn't start it)."
fi

echo "All services stopped."
