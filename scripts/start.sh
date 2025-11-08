#!/usr/bin/env bash
# Hybrid run: DBs in containers; backend, crawler, frontend, and mocksite locally (logs to terminal)
# - Starts Postgres + Chroma via Docker Compose
# - Launches backend (uvicorn), crawler (uvicorn), frontend (streamlit), and mocksite (python) locally
# - All logs go to the terminal; Ctrl+C stops all
set -euo pipefail

ROOT="$(cd "$(dirname "$0")"/.. && pwd)"
cd "$ROOT"

# 0) Ensure Ollama is running (for local LLM)
OLLAMA_URL="http://localhost:11434"
if command -v curl >/dev/null 2>&1; then
  if ! curl -s --max-time 2 "$OLLAMA_URL/api/tags" | grep -q '"models"'; then
    if command -v ollama >/dev/null 2>&1; then
      echo "[run] Ollama not running, attempting to start it in the background..."
      mkdir -p .run
      nohup ollama serve > .run/ollama.log 2>&1 &
      sleep 2
      if curl -s --max-time 2 "$OLLAMA_URL/api/tags" | grep -q '"models"'; then
        echo "[run] Ollama started successfully."
      else
        echo "[run] Warning: Ollama did not start successfully. Please run 'ollama serve' manually if you need local LLMs."
      fi
    else
      echo "[run] Warning: Ollama not found. Please install from https://ollama.com/download if you want local LLM support."
    fi
  else
    echo "[run] Ollama is already running."
  fi
else
  echo "[run] curl not found; cannot check Ollama status."
fi

# 1) Start containerized databases/services
echo "[run] Starting container services (db, chroma, redis)"
docker compose up -d db chroma redis

# 2) Resolve runner (uv or local venv)
PYBIN="python3"
USE_UV=0
if command -v uv >/dev/null 2>&1; then
  echo "[run] Using 'uv run' for commands"
  USE_UV=1
elif [ -x .venv/bin/python ]; then
  echo "[run] Using .venv Python"
  PYBIN=".venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYBIN="python3"
else
  echo "[run] python3 not found; please run ./scripts/install.sh first"
  exit 1
fi

# 3) Common environment for services to talk to containerized DBs
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://rag:ragpassword@localhost:5432/rag}"
export CHROMA_SERVER_HOST="${CHROMA_SERVER_HOST:-localhost}"
export CHROMA_SERVER_HTTP_PORT="${CHROMA_SERVER_HTTP_PORT:-8001}"
export OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://localhost:11434}"

# Add src directories to PYTHONPATH for proper imports
export PYTHONPATH="${ROOT}/backend/src:${ROOT}/crawler_service/src:${ROOT}/frontend/src:${ROOT}/shared/src:${ROOT}:${PYTHONPATH:-}"

# Backend <-> Crawler wiring for local run
export CRAWLER_SERVICE_URL="${CRAWLER_SERVICE_URL:-http://localhost:8090}"
# Frontend -> API URL
export API_BASE_URL="${API_BASE_URL:-http://localhost:8000/api/v1}"

run_cmd() {
  if [ "$USE_UV" -eq 1 ]; then
    uv run "$@"
  else
    "$PYBIN" "$@"
  fi
}

echo "[run] Starting all local services with auto-reload (logs will appear below; Ctrl+C to stop all)"

set +e

# Start backend with auto-reload (watches backend/ and shared/ directories only)
run_cmd -m uvicorn backend.api_server:app --host 0.0.0.0 --port 8000 --reload --reload-dir backend/src --reload-dir shared &
BACKEND_PID=$!
sleep 1

# Start crawler with auto-reload (watches crawler_service/ and shared/ directories only)
run_cmd -m uvicorn crawler_service.app:app --host 0.0.0.0 --port 8090 --reload --reload-dir crawler_service/src --reload-dir shared &
CRAWLER_PID=$!
sleep 1

# Start frontend with auto-reload (streamlit has this by default)
run_cmd -m streamlit run frontend/src/frontend/main.py --server.port 8501 &
FRONTEND_PID=$!
sleep 1

# Start mocksite (simple HTTP server, no reload needed for static content)
run_cmd mocksite/run_mocksite.py &
MOCKSITE_PID=$!
sleep 1

trap 'echo "[run] Shutting down..."; kill $BACKEND_PID $CRAWLER_PID $FRONTEND_PID $MOCKSITE_PID 2>/dev/null || true; exit 0' INT TERM

echo "[run] All services started with auto-reload enabled."
echo "- API:      http://localhost:8000/docs (auto-reloads on code changes)"
echo "- Frontend: http://localhost:8501 (auto-reloads on code changes)"
echo "- Crawler:  http://localhost:8090/docs (auto-reloads on code changes)"
echo "- Mocksite: http://localhost:8081"
echo ""
echo "Code changes in backend/ (for API), crawler_service/ (for crawler), or shared/ (for both) will trigger automatic reload."

wait $BACKEND_PID $CRAWLER_PID $FRONTEND_PID $MOCKSITE_PID
