# ============================================================================
# Multi-stage Dockerfile for Trading Bot Service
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
    && rm -rf /var/lib/apt/lists/*

# Copy unified requirements from root (SINGLE SOURCE OF TRUTH)
COPY requirements.txt .

# Install Python dependencies to /app/.venv
RUN python -m venv /app/.venv && \
    /app/.venv/bin/pip install --no-cache-dir --upgrade pip && \
    /app/.venv/bin/pip install --no-cache-dir -r requirements.txt

# Copy shared dependencies
COPY shared/ /app/shared/

# Copy config directory
COPY config/ /app/config/

# Copy tradingbot application
COPY tradingbot/ /app/tradingbot/

# -----------------------------------------------------------------------------
# Stage 2: Runtime - Minimal production image
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

WORKDIR /app

# Install only runtime dependencies (curl for health checks)
RUN apt-get update && apt-get install -y --no-install-recommends \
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

# Copy tradingbot application with correct ownership
COPY --from=builder --chown=appuser:appuser /app/tradingbot /app/tradingbot

# Set environment variables
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH=/app:$PYTHONPATH
ENV PYTHONUNBUFFERED=1

# Create logs directory with proper permissions
RUN mkdir -p /app/logs && chown appuser:appuser /app/logs && chmod 755 /app/logs

USER appuser

# Expose port for health check API
EXPOSE 8001

# Health check via the actual FastAPI health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=5 \
    CMD curl -f http://localhost:8001/health || exit 1

# Run the trading bot
CMD ["python", "tradingbot/main.py"]

