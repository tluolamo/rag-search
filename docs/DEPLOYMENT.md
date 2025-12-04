# Deployment Guide

Complete instructions for deploying RAG Search to production.

## Pre-Deployment Checklist

- [ ] All tests pass: `poe test`
- [ ] Type checking passes: `poe type-check`
- [ ] Linting passes: `poe lint`
- [ ] Docker images build successfully
- [ ] Environment variables configured
- [ ] Database backups created
- [ ] Security review completed

## Docker Compose Deployment

### Quick Start

```bash
# Build images
docker-compose build

# Start services
docker-compose up -d

# Verify all services running
docker-compose ps

# View logs
docker-compose logs -f
```

### Production Configuration

Create `.env.production`:

```bash
# LLM
DEFAULT_LLM_MODEL=qwen2.5:0.5b
OLLAMA_BASE_URL=http://ollama:11434
LLM_PROVIDER=ollama

# Database
DATABASE_URL=postgresql+psycopg://rag:securepassword@db:5432/rag

# Cache
REDIS_HOST=redis
REDIS_PORT=6379

# API
API_HOST=0.0.0.0
API_PORT=8000

# Observability
OPENTELEMETRY_ENABLED=1
OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4317

# Security
ENVIRONMENT=production
DEBUG=false
```

### Running with Production Config

```bash
# Load environment
export $(cat .env.production | xargs)

# Start services
docker-compose --file docker-compose.yml \
               --env-file .env.production \
               up -d
```

## Kubernetes Deployment

### Prerequisites

- Kubernetes cluster (v1.24+)
- `kubectl` configured
- Container registry access

### Helm Values (example)

```yaml
# values-production.yaml

backend:
  replicas: 3
  image: registry.example.com/rag-search-backend:v1.0.0
  resources:
    requests:
      cpu: 500m
      memory: 512Mi
    limits:
      cpu: 2000m
      memory: 2Gi

frontend:
  replicas: 2
  image: registry.example.com/rag-search-frontend:v1.0.0
  resources:
    requests:
      cpu: 200m
      memory: 256Mi

crawler:
  replicas: 2
  image: registry.example.com/rag-search-crawler:v1.0.0
  resources:
    requests:
      cpu: 1000m
      memory: 1Gi

postgresql:
  persistence:
    size: 50Gi
  resources:
    requests:
      cpu: 500m
      memory: 1Gi

chromadb:
  persistence:
    size: 100Gi

redis:
  persistence:
    size: 10Gi
```

### Deploy

```bash
# Install Helm chart
helm install rag-search ./helm \
  --namespace rag-search \
  --create-namespace \
  --values values-production.yaml

# Verify
kubectl get pods -n rag-search
kubectl logs -n rag-search deployment/rag-search-backend
```

## Database Setup

### PostgreSQL

```sql
-- Create database
CREATE DATABASE rag;

-- Create user
CREATE USER rag WITH PASSWORD 'securepassword';

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE rag TO rag;

-- Enable extensions
\c rag
CREATE EXTENSION IF NOT EXISTS uuid-ossp;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Tables are auto-created by SQLAlchemy on first run
```

### Backup and Restore

```bash
# Backup
pg_dump -h db-host -U rag rag | gzip > rag_backup.sql.gz

# Restore
gunzip -c rag_backup.sql.gz | psql -h db-host -U rag rag
```

## Vector Database Setup

### ChromaDB Persistent Storage

```bash
# Create persistent volume
mkdir -p /data/chromadb

# Set permissions
chmod 755 /data/chromadb

# In docker-compose.yml
chromadb:
  volumes:
    - /data/chromadb:/data
```

### ChromaDB Backup

```bash
# Backup collections
docker-compose exec chromadb tar czf /data/backup.tar.gz /data

# Restore
docker-compose exec chromadb tar xzf /data/backup.tar.gz -C /
```

## Observability Setup

### Prometheus

Metrics are automatically scraped from:
- Backend: `localhost:8000/metrics`
- Crawler: `localhost:8090/metrics`

### Grafana

1. Access at http://localhost:3000
2. Login: admin/admin
3. Add Prometheus datasource: http://prometheus:9090
4. Import dashboards from `/docker/observability/grafana-provisioning/`

### Tempo

Distributed tracing for request tracking:

```bash
# Query traces
curl http://localhost:3200/api/traces
```

## Security Hardening

### API Security

```bash
# Enable HTTPS
ENABLE_HTTPS=true
SSL_CERT_PATH=/etc/ssl/certs/server.crt
SSL_KEY_PATH=/etc/ssl/private/server.key

# Enable CORS
ALLOWED_ORIGINS=https://example.com

# Rate limiting
RATE_LIMIT_PER_MINUTE=100
```

### Database Security

```bash
# Enable SSL connections
DATABASE_URL=postgresql+psycopg://rag:pass@db/rag?sslmode=require

# Create read-only user for analytics
CREATE USER rag_readonly WITH PASSWORD 'readonly_pass';
GRANT SELECT ON ALL TABLES IN SCHEMA public TO rag_readonly;
```

### Container Security

```dockerfile
# Use non-root user
USER appuser

# Read-only filesystem
RUN chmod 555 /app

# No privileged mode
# --cap-drop=ALL
```

## Load Balancing

### Nginx Configuration

```nginx
upstream backend {
    server backend-1:8000;
    server backend-2:8000;
    server backend-3:8000;
}

upstream frontend {
    server frontend-1:8501;
    server frontend-2:8501;
}

server {
    listen 80;
    server_name api.example.com;

    location /api/v1/ {
        proxy_pass http://backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Timeouts for long-running operations
        proxy_read_timeout 300s;
        proxy_connect_timeout 75s;
    }

    location / {
        proxy_pass http://frontend;
        proxy_set_header Host $host;
    }
}
```

## Monitoring & Alerting

### Health Checks

```bash
# Backend
curl -f http://localhost:8000/health || exit 1

# Crawler
curl -f http://localhost:8090/health || exit 1
```

### Common Alerts

```yaml
# Prometheus alert rules
groups:
  - name: rag-search
    rules:
      - alert: BackendDown
        expr: up{job="backend"} == 0
        for: 1m

      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
        for: 5m

      - alert: SlowResponses
        expr: histogram_quantile(0.95, request_duration_seconds) > 5
        for: 5m
```

## Scaling Guidelines

### When to Scale Backend

- CPU > 70% for 10+ minutes
- Error rate > 1%
- P95 response time > 2 seconds

### When to Scale Crawler

- Crawl jobs queuing up
- CPU > 80% consistently
- Embedding generation slow

### When to Scale Database

- Connection pool exhausted
- Query latency increasing
- Disk usage > 80%

## Rollback Procedures

### Docker Compose

```bash
# Keep previous image tags
docker-compose down
docker image tag rag-search-backend:latest rag-search-backend:v1.0.0
docker image pull rag-search-backend:v1.1.0

# Rollback
docker image tag rag-search-backend:v1.0.0 rag-search-backend:latest
docker-compose up -d
```

### Kubernetes

```bash
# View deployment history
kubectl rollout history deployment/rag-search-backend

# Rollback to previous version
kubectl rollout undo deployment/rag-search-backend
```

## Upgrade Procedures

### Zero-Downtime Upgrade

1. **Prepare new version**
   ```bash
   docker build -t rag-search-backend:v2.0.0 backend/
   ```

2. **Update deployment (rolling)**
   ```bash
   # Docker Compose: stop old, start new
   docker-compose up -d --no-deps --build

   # Kubernetes: automatic rolling update
   kubectl set image deployment/rag-search-backend \
     rag-search-backend=registry/rag-search-backend:v2.0.0
   ```

3. **Verify health**
   ```bash
   curl http://localhost:8000/health
   ```

4. **Rollback if needed**
   ```bash
   kubectl rollout undo deployment/rag-search-backend
   ```

## Performance Tuning

### Database Connection Pooling

```python
# backend/src/backend/config.py
SQLALCHEMY_POOL_SIZE = 20
SQLALCHEMY_MAX_OVERFLOW = 10
SQLALCHEMY_POOL_RECYCLE = 3600
```

### Cache Configuration

```bash
# Redis memory policy
maxmemory 2gb
maxmemory-policy allkeys-lru
```

### Embedding Batch Size

```bash
# crawler_service config
EMBEDDING_BATCH_SIZE = 64  # Increase for more memory
```

## Troubleshooting

### Services Not Starting

```bash
# Check logs
docker-compose logs api

# Check port availability
lsof -i :8000

# Check resource limits
docker stats
```

### Database Connection Issues

```bash
# Test connection
psql -h db-host -U rag -c "SELECT 1"

# Check pool status
docker-compose exec db psql -U rag -c "SELECT count(*) FROM pg_stat_activity"
```

### High Memory Usage

```bash
# Check memory by service
docker stats --no-stream

# Reduce batch sizes or pool sizes
# Restart services with new config
```

## Maintenance

### Regular Tasks

- **Daily**: Check health endpoints, review logs
- **Weekly**: Backup database and vector store
- **Monthly**: Update dependencies, security patches
- **Quarterly**: Full disaster recovery drill

### Backup Strategy

```bash
#!/bin/bash
# backup.sh - Daily backup script

DATE=$(date +%Y-%m-%d)
BACKUP_DIR=/backups/$DATE

mkdir -p $BACKUP_DIR

# Database
pg_dump -h db -U rag rag | gzip > $BACKUP_DIR/db.sql.gz

# ChromaDB
docker-compose exec chromadb tar czf /data/chromadb_$DATE.tar.gz /data

# Keep last 30 days
find /backups -mtime +30 -delete
```

---

**Last Updated**: December 7, 2025
