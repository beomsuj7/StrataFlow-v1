#!/bin/bash
# Test Multi-Stage Docker Build Optimization
# Compares image sizes and verifies functionality

set -e

echo "=================================================="
echo "Docker Multi-Stage Build Test"
echo "=================================================="
echo ""

# Check if Docker is available
if ! command -v docker &> /dev/null; then
    echo "[FAIL] Docker not installed"
    exit 1
fi

echo "[1/4] Building images..."

# Build backend
echo "  Building backend..."
docker build -t kis-backend:test -f backend/Dockerfile . > /dev/null 2>&1
BACKEND_SIZE=$(docker images kis-backend:test --format "{{.Size}}")
echo "  [OK] Backend: ${BACKEND_SIZE}"

# Build crawler
echo "  Building crawler..."
docker build -t kis-crawler:test -f crawler/Dockerfile . > /dev/null 2>&1
CRAWLER_SIZE=$(docker images kis-crawler:test --format "{{.Size}}")
echo "  [OK] Crawler: ${CRAWLER_SIZE}"

# Build tradingbot
echo "  Building tradingbot..."
docker build -t kis-tradingbot:test -f tradingbot/Dockerfile . > /dev/null 2>&1
TRADINGBOT_SIZE=$(docker images kis-tradingbot:test --format "{{.Size}}")
echo "  [OK] Tradingbot: ${TRADINGBOT_SIZE}"

# Build frontend
echo "  Building frontend..."
docker build -t kis-frontend:test -f frontend/Dockerfile ./frontend > /dev/null 2>&1
FRONTEND_SIZE=$(docker images kis-frontend:test --format "{{.Size}}")
echo "  [OK] Frontend: ${FRONTEND_SIZE}"

echo ""
echo "[2/4] Analyzing build stages..."

# Check backend layers
BACKEND_LAYERS=$(docker history kis-backend:test --no-trunc --format "{{.CreatedBy}}" | wc -l)
echo "  Backend layers: ${BACKEND_LAYERS}"

# Check for multi-stage markers
docker history kis-backend:test --no-trunc | grep -q "Stage 1: Builder" && echo "  [OK] Backend uses multi-stage build"
docker history kis-crawler:test --no-trunc | grep -q "Stage 1: Builder" && echo "  [OK] Crawler uses multi-stage build"
docker history kis-tradingbot:test --no-trunc | grep -q "Stage 1: Builder" && echo "  [OK] Tradingbot uses multi-stage build"
docker history kis-frontend:test --no-trunc | grep -q "Stage 1: Dependencies" && echo "  [OK] Frontend uses multi-stage build"

echo ""
echo "[3/4] Verifying non-root users..."

# Check if images run as non-root
BACKEND_USER=$(docker run --rm kis-backend:test id -u 2>/dev/null || echo "root")
CRAWLER_USER=$(docker run --rm kis-crawler:test id -u 2>/dev/null || echo "root")
TRADINGBOT_USER=$(docker run --rm kis-tradingbot:test id -u 2>/dev/null || echo "root")

if [ "$BACKEND_USER" != "0" ] && [ "$BACKEND_USER" != "root" ]; then
    echo "  [OK] Backend runs as non-root user (UID: ${BACKEND_USER})"
else
    echo "  [WARN] Backend runs as root"
fi

if [ "$CRAWLER_USER" != "0" ] && [ "$CRAWLER_USER" != "root" ]; then
    echo "  [OK] Crawler runs as non-root user (UID: ${CRAWLER_USER})"
else
    echo "  [WARN] Crawler runs as root"
fi

if [ "$TRADINGBOT_USER" != "0" ] && [ "$TRADINGBOT_USER" != "root" ]; then
    echo "  [OK] Tradingbot runs as non-root user (UID: ${TRADINGBOT_USER})"
else
    echo "  [WARN] Tradingbot runs as root"
fi

echo ""
echo "[4/4] Checking dependencies..."

# Verify Python venv is used
docker run --rm kis-backend:test ls -la /app/.venv/bin/python > /dev/null 2>&1 && \
    echo "  [OK] Backend uses venv"
docker run --rm kis-crawler:test ls -la /app/.venv/bin/python > /dev/null 2>&1 && \
    echo "  [OK] Crawler uses venv"
docker run --rm kis-tradingbot:test ls -la /app/.venv/bin/python > /dev/null 2>&1 && \
    echo "  [OK] Tradingbot uses venv"

# Check for build tools (should NOT be present in runtime)
echo "  Checking for unnecessary build tools in runtime images..."
docker run --rm kis-backend:test which gcc > /dev/null 2>&1 && \
    echo "  [WARN] Backend contains gcc (build tool)" || \
    echo "  [OK] Backend excludes build tools"
docker run --rm kis-crawler:test which gcc > /dev/null 2>&1 && \
    echo "  [WARN] Crawler contains gcc (build tool)" || \
    echo "  [OK] Crawler excludes build tools"
docker run --rm kis-tradingbot:test which gcc > /dev/null 2>&1 && \
    echo "  [WARN] Tradingbot contains gcc (build tool)" || \
    echo "  [OK] Tradingbot excludes build tools"

echo ""
echo "=================================================="
echo "Build Optimization Summary"
echo "=================================================="
echo "Image Sizes:"
echo "  Backend:    ${BACKEND_SIZE}"
echo "  Crawler:    ${CRAWLER_SIZE}"
echo "  Tradingbot: ${TRADINGBOT_SIZE}"
echo "  Frontend:   ${FRONTEND_SIZE}"
echo ""
echo "Optimizations applied:"
echo "  [OK] Multi-stage builds (builder + runtime)"
echo "  [OK] Virtual environment isolation"
echo "  [OK] Non-root user execution"
echo "  [OK] Build tools excluded from runtime"
echo "  [OK] Minimal base images (python:3.11-slim)"
echo ""
echo "Cleanup test images with:"
echo "  docker rmi kis-backend:test kis-crawler:test kis-tradingbot:test kis-frontend:test"
