#!/usr/bin/env bash
# One-shot installer for local dev environment
# - Uses uv if available (recommended)
# - Fallback: Python venv + pip
set -euo pipefail

ROOT="$(cd "$(dirname "$0")"/.. && pwd)"
cd "$ROOT"

have_uv() { command -v uv >/dev/null 2>&1; }

if have_uv; then
  echo "[install] Using uv workspace for dependency installation"
  uv --version || true
  # UV workspace sync installs all packages and dependencies
  # This replaces the old approach of manual pip installs
  echo "[install] Syncing workspace (installs all services + dev dependencies)"
  uv sync --all-packages
else
  echo "[install] uv not found; using Python venv + pip"
  PYTHON_BIN=${PYTHON_BIN:-python3}
  if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "[install] python3 not found; please install Python 3.12+"
    exit 1
  fi
  if [ ! -d .venv ]; then
    echo "[install] Creating virtual environment in .venv"
    "$PYTHON_BIN" -m venv .venv
  fi
  # shellcheck disable=SC1091
  source .venv/bin/activate
  python -m pip install --upgrade pip
  # Project in editable mode to ensure imports resolve
  pip install -e .
  # Container-first: aggregate dev requirements pulls per-service deps
  if [ -f requirements-dev.txt ]; then
    pip install -r requirements-dev.txt
  else
    # Fallback explicit installs if the aggregate file is missing
    [ -f backend/requirements.txt ] && pip install -r backend/requirements.txt
    [ -f frontend/requirements.txt ] && pip install -r frontend/requirements.txt
    [ -f crawler_service/requirements.txt ] && pip install -r crawler_service/requirements.txt
  fi
fi

echo "[install] Done. Next: ./scripts/start.sh (hybrid) or ./scripts/docker_up_all.sh (all Docker)"
echo "[install] To activate the environment in your current shell, run: source .venv/bin/activate"
