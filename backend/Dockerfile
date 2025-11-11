# Multi-stage build for minimal backend API image
FROM python:3.12-slim AS builder

WORKDIR /build

# Install only build dependencies needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency spec (kept small for cache stability)
COPY backend/requirements.txt ./requirements.txt

# Create a virtual environment and install dependencies
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Install backend dependencies
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r requirements.txt

# Final stage - runtime only
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Copy only the virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Copy backend and shared source code
COPY backend/src/backend ./backend
COPY shared/src/rag_utils ./rag_utils

# Add backend to Python path for imports
ENV PYTHONPATH="/app:$PYTHONPATH"

# Create necessary directories
RUN mkdir -p backend/db/chroma_db && \
    # Create non-root user for security
    useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["uvicorn", "backend.api_server:app", "--host", "0.0.0.0", "--port", "8000"]
