# Multi-stage build for minimal crawler service image
FROM python:3.12-slim AS builder

WORKDIR /build

# Install only build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
  gcc g++ \
  && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy dependency spec and install crawler service dependencies
COPY crawler_service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
  pip install --no-cache-dir -r requirements.txt

# Final stage - runtime only
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
  PYTHONUNBUFFERED=1 \
  PATH="/opt/venv/bin:$PATH"

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Copy crawler service and shared code
COPY crawler_service/src/crawler_service ./crawler_service
COPY shared/src/rag_utils ./rag_utils

# Add to Python path for imports
ENV PYTHONPATH="/app:$PYTHONPATH"

# Create non-root user
RUN useradd -m -u 1000 appuser && \
  chown -R appuser:appuser /app

USER appuser

EXPOSE 8090

CMD ["uvicorn", "crawler_service.app:app", "--host", "0.0.0.0", "--port", "8090"]
