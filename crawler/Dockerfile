# ============================================================================
# Multi-stage Dockerfile for Crawler Service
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
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy unified requirements from root (SINGLE SOURCE OF TRUTH)
COPY requirements.txt .

# Install Python dependencies to /app/.venv
# NOTE: torch CPU-only installed separately to avoid 3GB+ CUDA download
RUN python -m venv /app/.venv && \
    /app/.venv/bin/pip install --no-cache-dir --upgrade pip && \
    /app/.venv/bin/pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    /app/.venv/bin/pip install --no-cache-dir -r requirements.txt && \
    /app/.venv/bin/pip install --no-cache-dir einops safetensors

# Copy shared dependencies
COPY shared/ /app/shared/

# Copy config directory
COPY config/ /app/config/

# Copy crawler application
COPY crawler/ /app/crawler/

# Clone Kronos financial foundation model (model code + architecture)
RUN git clone --depth 1 https://github.com/shiyu-coder/Kronos.git /app/kronos

# Pre-download HuggingFace models into the image so they are available offline.
# This avoids re-downloading ~500MB on every container start.
ENV HF_HOME=/app/.hf_cache
RUN /app/.venv/bin/python -c "\
from transformers import AutoTokenizer, AutoModelForSequenceClassification; \
AutoTokenizer.from_pretrained('snunlp/KR-FinBert-SC'); \
AutoModelForSequenceClassification.from_pretrained('snunlp/KR-FinBert-SC'); \
print('OK: KR-FinBert-SC cached')"

# Pre-download Kronos models from HuggingFace
RUN PYTHONPATH=/app/kronos:$PYTHONPATH /app/.venv/bin/python -c "\
import sys; sys.path.insert(0, '/app/kronos'); \
from model import KronosTokenizer, Kronos; \
KronosTokenizer.from_pretrained('NeoQuasar/Kronos-Tokenizer-2k'); \
Kronos.from_pretrained('NeoQuasar/Kronos-mini'); \
print('OK: Kronos-mini + Tokenizer-2k cached')"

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

# Copy crawler application with correct ownership
COPY --from=builder --chown=appuser:appuser /app/crawler /app/crawler

# Copy Kronos model code from builder
COPY --from=builder --chown=appuser:appuser /app/kronos/model /app/kronos/model

# Copy pre-downloaded HuggingFace models from builder
COPY --from=builder --chown=appuser:appuser /app/.hf_cache /app/.hf_cache

# Set environment variables
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH=/app:/app/kronos:$PYTHONPATH
ENV PYTHONUNBUFFERED=1
# Use baked-in HF model cache; skip network checks at runtime
ENV HF_HOME=/app/.hf_cache
ENV TRANSFORMERS_OFFLINE=1

# Create logs directory with proper permissions
RUN mkdir -p /app/logs && chown appuser:appuser /app/logs && chmod 755 /app/logs

USER appuser

# Expose port for health check API
EXPOSE 8002

# Health check via the actual FastAPI health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=5 \
    CMD curl -f http://localhost:8002/health || exit 1

# Run the crawler
CMD ["python", "crawler/main.py"]

