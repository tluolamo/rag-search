"""Root conftest.py - Configure Python path for src/ structure."""

import sys
from pathlib import Path

# Add all service src directories to sys.path for unified pytest discovery
# This allows pytest to find and import backend, crawler_service, shared packages
repo_root = Path(__file__).parent
sys.path.insert(0, str(repo_root / "backend" / "src"))
sys.path.insert(0, str(repo_root / "crawler_service" / "src"))
# Frontend removed - it has no tests and adding it causes pytest-asyncio collection issues
sys.path.insert(0, str(repo_root / "shared" / "src"))
