# ============================================================================
# Multi-stage Dockerfile for Backend API
# Optimized for production: minimal distroless image, separate build stage
# ============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Builder - Install dependencies and compile packages
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    make \
    postgresql-client \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy unified requirements from root (SINGLE SOURCE OF TRUTH)
COPY requirements.txt .

# Install Python dependencies to /app/.venv
RUN python -m venv /app/.venv && \
    /app/.venv/bin/pip install --no-cache-dir --upgrade pip && \
    /app/.venv/bin/pip install --no-cache-dir -r requirements.txt

# Copy shared dependencies
COPY shared/ /app/shared/

# Copy config directory (create if missing to prevent COPY failure)
COPY config/ /app/config/

# Copy backend application code
COPY backend/ /app/backend/

# Copy Alembic configuration and migration scripts
COPY alembic.ini /app/alembic.ini
COPY alembic/ /app/alembic/

# -----------------------------------------------------------------------------
# Stage 2: Runtime - Minimal production image
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

WORKDIR /app

# Install only runtime dependencies (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    postgresql-client \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security (before copying files)
RUN useradd -m -u 1000 appuser

# Copy virtual environment from builder with correct ownership
COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv

# Copy shared dependencies with correct ownership
COPY --from=builder --chown=appuser:appuser /app/shared /app/shared

# Copy config directory with correct ownership
COPY --from=builder --chown=appuser:appuser /app/config /app/config

# Copy backend application with correct ownership
COPY --from=builder --chown=appuser:appuser /app/backend /app/backend

# Copy entrypoint script and ensure executable
COPY --from=builder --chown=appuser:appuser /app/backend/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

# Copy Alembic configuration and migration scripts with correct ownership
COPY --from=builder --chown=appuser:appuser /app/alembic.ini /app/alembic.ini
COPY --from=builder --chown=appuser:appuser /app/alembic /app/alembic

# Add backend directory to Python path so 'app.*' imports work
# /app is needed for 'shared.*' and 'backend.*' package imports
ENV PYTHONPATH=/app:/app/backend:$PYTHONPATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1

# Create logs directory with proper permissions
RUN mkdir -p /app/logs && chown appuser:appuser /app/logs && chmod 755 /app/logs

USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run Alembic migrations, then start the application
# entrypoint.sh handles: fresh DB, existing DB with/without alembic_version
CMD ["sh", "/app/entrypoint.sh"]

