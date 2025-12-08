# Scripts

Utility scripts for development and deployment.

**Note:** For most development tasks, use [Poe the Poet](https://poethepoet.natn.io/) tasks instead:
- `poe install` - Install dependencies
- `poe dev` - Start development servers
- `poe docker-up` - Start Docker services
- `poe test` - Run tests
- Run `poe --help` for all available tasks

The scripts below are used internally by poe tasks and can also be run directly.

## Development Scripts

### `check_file_length.py`
Enforces maximum file length (500 lines) for Python files.

```bash
python scripts/check_file_length.py
```

**Exit codes:**
- `0`: All files pass
- `1`: One or more files exceed limit

**Configuration:**
- `MAX_LINES = 500` (edit in script to change)
- Automatically excludes: `.venv`, `__pycache__`, `.git`, etc.

### `install.sh`
One-command setup for local development.

**Recommended:** Use `poe install` instead.

```bash
./scripts/install.sh
```

Installs dependencies using `uv` (or falls back to pip).

### `start.sh`
Hybrid startup: databases in containers, services locally.

**Recommended:** Use `poe dev` instead.

```bash
./scripts/start.sh
```

Starts:
- PostgreSQL + ChromaDB (containers)
- Backend API + Crawler + Frontend (local processes)

### `stop.sh`
Stop all local services started by `start.sh`.

**Recommended:** Use `poe dev-stop` instead.

```bash
./scripts/stop.sh
```

## Docker Scripts

### `docker_up_all.sh`
Start full stack in containers.

**Recommended:** Use `poe docker-up` instead.

```bash
./scripts/docker_up_all.sh
```

### `docker_down_all.sh`
Stop all containers.

**Recommended:** Use `poe docker-down` instead.

```bash
./scripts/docker_down_all.sh
```

## Pre-commit Hooks

Install pre-commit hooks to run checks automatically:

```bash
pre-commit install
```

Hooks run:
1. File length check (500 lines max)
2. Ruff linting (auto-fix)
3. Black formatting

Manual run:
```bash
pre-commit run --all-files
```
