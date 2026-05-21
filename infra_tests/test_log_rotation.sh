#!/bin/bash
# Test Docker Compose Log Rotation Configuration

echo "=================================================="
echo "Docker Compose Log Rotation Test"
echo "=================================================="
echo ""

# Check if docker-compose.yml exists
if [ ! -f "docker-compose.yml" ]; then
    echo "[FAIL] docker-compose.yml not found"
    exit 1
fi

echo "[1/3] Validating docker-compose.yml syntax..."
docker compose config > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "  [OK] docker-compose.yml syntax valid"
else
    echo "  [FAIL] docker-compose.yml syntax invalid"
    exit 1
fi

echo ""
echo "[2/3] Checking logging configuration..."

# Extract logging configuration for each service
SERVICES=("db" "redis" "elasticsearch" "kibana" "backend" "crawler" "trading-bot" "frontend")

for SERVICE in "${SERVICES[@]}"; do
    # Check if service has logging configuration
    if docker compose config | grep -A 10 "${SERVICE}:" | grep -q "logging:"; then
        # Extract max-size and max-file
        MAX_SIZE=$(docker compose config | grep -A 10 "${SERVICE}:" | grep "max-size:" | awk '{print $2}' | tr -d '"' || echo "not set")
        MAX_FILE=$(docker compose config | grep -A 10 "${SERVICE}:" | grep "max-file:" | awk '{print $2}' | tr -d '"' || echo "not set")
        
        if [ "$MAX_SIZE" != "not set" ] && [ "$MAX_FILE" != "not set" ]; then
            echo "  [OK] ${SERVICE}: max-size=${MAX_SIZE}, max-file=${MAX_FILE}"
        else
            echo "  [WARN] ${SERVICE}: partial logging config"
        fi
    else
        echo "  [FAIL] ${SERVICE}: no logging configuration"
    fi
done

echo ""
echo "[3/3] Testing log rotation with running containers..."

# Check if any containers are running
RUNNING_CONTAINERS=$(docker compose ps -q 2>/dev/null | wc -l)

if [ $RUNNING_CONTAINERS -eq 0 ]; then
    echo "  ℹ No containers running. Start with: docker compose up -d"
else
    echo "  [OK] Found $RUNNING_CONTAINERS running container(s)"
    
    # Check actual log driver configuration
    for SERVICE in "${SERVICES[@]}"; do
        CONTAINER_NAME=$(docker compose ps -q ${SERVICE} 2>/dev/null)
        
        if [ -n "$CONTAINER_NAME" ]; then
            LOG_DRIVER=$(docker inspect ${CONTAINER_NAME} --format '{{.HostConfig.LogConfig.Type}}' 2>/dev/null)
            MAX_SIZE=$(docker inspect ${CONTAINER_NAME} --format '{{index .HostConfig.LogConfig.Config "max-size"}}' 2>/dev/null)
            MAX_FILE=$(docker inspect ${CONTAINER_NAME} --format '{{index .HostConfig.LogConfig.Config "max-file"}}' 2>/dev/null)
            
            if [ "$LOG_DRIVER" = "json-file" ]; then
                echo "  [OK] ${SERVICE}: driver=${LOG_DRIVER}, max-size=${MAX_SIZE}, max-file=${MAX_FILE}"
            else
                echo "  [WARN] ${SERVICE}: using driver=${LOG_DRIVER} (not json-file)"
            fi
        fi
    done
fi

echo ""
echo "=================================================="
echo "Log Rotation Configuration Summary"
echo "=================================================="
echo "Configured logging driver: json-file"
echo "Default max-size: 10m (10 MB per log file)"
echo "Default max-file: 3 (3 rotated files + 1 current)"
echo "Elasticsearch max-size: 20m (larger for high-volume logs)"
echo ""
echo "Total disk usage per service: ~40 MB (4 files × 10 MB)"
echo "Total disk usage (elasticsearch): ~100 MB (5 files × 20 MB)"
echo ""
echo "View logs:"
echo "  docker compose logs <service_name>"
echo "  docker compose logs --tail=100 -f backend"
echo ""
echo "Log files location:"
echo "  Linux/Mac: /var/lib/docker/containers/<container_id>/<container_id>-json.log"
echo "  Windows: %PROGRAMDATA%\\Docker\\containers\\<container_id>\\<container_id>-json.log"
