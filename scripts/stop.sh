#!/usr/bin/env bash
# Stop all local and container services for RAG Search
set -euo pipefail

ROOT="$(cd "$(dirname "$0")"/.. && pwd)"
cd "$ROOT"

# 1. Kill any stray processes on known ports (8000, 8090, 8501, 8081)
for port in 8000 8090 8501 8081; do
  for pid in $(lsof -ti :$port); do
    kill -9 "$pid" 2>/dev/null || true
    echo "[stop] Force killed process on port $port (PID $pid)"
  done
done

# 2. Stop containers
if command -v docker >/dev/null 2>&1 && docker compose ps >/dev/null 2>&1; then
  echo "[stop] Stopping containers (db, chroma, api, frontend, crawler, mocksite)"
  docker compose stop db chroma api frontend crawler mocksite || true
else
  echo "[stop] Docker compose not found or not running."
fi

echo "[stop] All services stopped."
