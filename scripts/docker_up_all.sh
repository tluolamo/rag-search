#!/usr/bin/env bash
# Start the full stack (Ollama + API + Frontend) in Docker.
# Note: Run this AFTER clearing Docker keychain credentials (see docs).
#
# Usage:
#   bash scripts/docker_up_all.sh
#
# Notes:
# - Requires Docker Desktop running.
# - Starts Ollama + API + Frontend containers together.
# - To stop: `docker compose down`

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# Use default Docker config (not temp overrides)
unset DOCKER_CONFIG || true
unset DOCKER_HOST || true

# On macOS with Docker Desktop, ensure we're using the desktop-linux context
if [[ "$(uname -s)" == "Darwin" ]]; then
  CURRENT_CONTEXT=$(docker context show 2>/dev/null || echo "default")
  if [[ "$CURRENT_CONTEXT" != "desktop-linux" ]]; then
    echo "Switching Docker context from '$CURRENT_CONTEXT' to 'desktop-linux'..."
    docker context use desktop-linux || {
      echo "Warning: Could not switch to desktop-linux context. Continuing with current context."
    }
  fi
fi

# Preflight: ensure Docker daemon is reachable
if ! docker info >/dev/null 2>&1; then
  echo "Error: Cannot connect to the Docker daemon." >&2
  echo "Hints:" >&2
  echo "  - Start Docker Desktop and wait until it says 'Docker is running'." >&2
  echo "  - Check that your context is correct: docker context ls" >&2
  echo "  - Then re-run: bash scripts/docker_up_all.sh" >&2
  exit 1
fi

echo "Ensuring native Ollama is running on host (http://localhost:11434)…"

ensure_host_ollama() {
  local pid_file="${REPO_ROOT}/.ollama_server.pid"
  local log_file="${REPO_ROOT}/.ollama_server.log"

  # If already reachable, do nothing
  if curl -sSf --max-time 2 http://localhost:11434 >/dev/null; then
    echo "  ✓ Ollama already running on host"
    return 0
  fi

  if ! command -v ollama >/dev/null 2>&1; then
    echo "Error: 'ollama' CLI not found. Install from https://ollama.com/download and try again." >&2
    exit 1
  fi

  echo "  … Starting 'ollama serve' in background (logs: ${log_file})"
  nohup ollama serve >"${log_file}" 2>&1 &
  echo $! > "${pid_file}"

  # Wait up to ~15s for server to come up
  for i in $(seq 1 15); do
    if curl -sSf --max-time 1 http://localhost:11434 >/dev/null; then
      echo "  ✓ Ollama started (pid $(cat "${pid_file}"))"
      return 0
    fi
    sleep 1
  done
  echo "Warning: Ollama did not become reachable yet. Continuing; the API will retry." >&2
}

ensure_host_ollama

warmup_ollama_model() {
  local model="${DEFAULT_LLM_MODEL:-qwen2.5:0.5b-instruct}"
  echo "Warming up Ollama model '${model}'…"
  # Pull the model (idempotent) and run a tiny prompt to load weights into memory
  if command -v ollama >/dev/null 2>&1; then
    ollama pull "${model}" >/dev/null 2>&1 || true
  fi
  # Best-effort warmup via HTTP (don’t fail startup if it errors)
  curl -sS -X POST http://localhost:11434/api/generate \
    -H 'Content-Type: application/json' \
    -d "{\"model\":\"${model}\",\"prompt\":\"ok\",\"stream\":false,\"options\":{\"num_predict\":16}}" \
    >/dev/null 2>&1 || true
}

warmup_ollama_model

echo "Starting full stack (API + Frontend + MockSite + Crawler)…"
docker compose up -d --build

# After containers start, print friendly URLs and optionally probe readiness
API_URL="http://localhost:8000"
FRONTEND_URL="http://localhost:8501"
OLLAMA_URL="http://localhost:11434"
MOCKSITE_URL="http://localhost:8081"
CRAWLER_URL="http://localhost:8090"
GRAFANA_URL="http://localhost:3000"
PROM_URL="http://localhost:9090"
TEMPO_URL="http://localhost:3200"

echo ""
echo "Services are starting. Quick links:"
echo "  - Frontend (Streamlit):       ${FRONTEND_URL}"
echo "  - API base:                   ${API_URL}/api/v1"
echo "  - API health:                 ${API_URL}/health"
echo "  - Ollama (host models):       ${OLLAMA_URL}"
echo "  - MockSite (crawler target):  ${MOCKSITE_URL}/index.html"
echo "  - Crawler Service API:        ${CRAWLER_URL}/docs"
echo "  - Grafana (dashboards):       ${GRAFANA_URL} (admin/admin)"
echo "  - Prometheus (metrics):       ${PROM_URL}"
echo "  - Tempo (traces):             ${TEMPO_URL}"
echo ""

# Lightweight readiness probes (best-effort; will not fail the script)
wait_for() {
  local url="$1"
  local name="$2"
  local tries=20
  local i
  for i in $(seq 1 "$tries"); do
    if curl -sSf --max-time 2 "$url" >/dev/null; then
      printf "  ✓ %s is reachable at %s\n" "$name" "$url"
      return 0
    fi
    sleep 1
  done
  printf "  … %s not reachable yet at %s (continuing)\n" "$name" "$url"
}

echo "Probing service readiness (best-effort)…"
wait_for "${API_URL}/health" "API"
wait_for "${FRONTEND_URL}" "Frontend"
wait_for "${MOCKSITE_URL}/index.html" "MockSite"
# Ollama may take longer on first model pull; only ping root on host
wait_for "${OLLAMA_URL}" "Ollama (host)"
wait_for "${CRAWLER_URL}/docs" "Crawler"
wait_for "${GRAFANA_URL}" "Grafana"
wait_for "${PROM_URL}" "Prometheus"
wait_for "${TEMPO_URL}/metrics" "Tempo"

echo "Done. To stop everything: bash scripts/docker_down_all.sh"
