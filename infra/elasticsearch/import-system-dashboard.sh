#!/bin/bash
# Import KIS System Health Dashboard to Kibana

set -e

KIBANA_HOST="${KIBANA_HOST:-localhost:5601}"
DASHBOARD_FILE="dashboard-system-health.ndjson"

echo "=================================================="
echo "Kibana Dashboard Import: System Health"
echo "=================================================="
echo "Target: http://${KIBANA_HOST}"
echo "Dashboard: ${DASHBOARD_FILE}"
echo ""

# Wait for Kibana to be ready
echo "[1/3] Waiting for Kibana..."
MAX_RETRIES=60
RETRY_COUNT=0

until curl -s "http://${KIBANA_HOST}/api/status" > /dev/null 2>&1; do
    RETRY_COUNT=$((RETRY_COUNT + 1))
    if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
        echo "  [FAIL] Kibana not ready after ${MAX_RETRIES} attempts"
        exit 1
    fi
    echo "  Kibana not ready, retrying in 5 seconds... (${RETRY_COUNT}/${MAX_RETRIES})"
    sleep 5
done
echo "  [OK] Kibana is ready"

# Import dashboard
echo ""
echo "[2/3] Importing dashboard..."
RESPONSE=$(curl -X POST "http://${KIBANA_HOST}/api/saved_objects/_import?overwrite=true" \
  -H "kbn-xsrf: true" \
  --form file=@${DASHBOARD_FILE} \
  2>/dev/null)

# Check if successful
if echo "$RESPONSE" | grep -q '"success":true'; then
    echo "  [OK] Dashboard imported successfully"
else
    echo "  [FAIL] Failed to import dashboard"
    echo "  Response: $RESPONSE"
    exit 1
fi

# Verify dashboard exists
echo ""
echo "[3/3] Verifying dashboard..."
DASHBOARD_CHECK=$(curl -s "http://${KIBANA_HOST}/api/saved_objects/dashboard/kis-system-health" \
  -H "kbn-xsrf: true" 2>/dev/null)

if echo "$DASHBOARD_CHECK" | grep -q '"id":"kis-system-health"'; then
    echo "  [OK] Dashboard verified"
else
    echo "  [WARN] Dashboard verification failed (may still work)"
fi

echo ""
echo "=================================================="
echo "Dashboard import completed!"
echo "=================================================="
echo "Access dashboard at:"
echo "http://${KIBANA_HOST}/app/dashboards#/view/kis-system-health"
echo ""
echo "Dashboard visualizations:"
echo "  1. CPU 사용률 (Area chart)"
echo "  2. 메모리 사용률 (Area chart)"
echo "  3. API 응답 시간 P50/P95/P99 (Line chart)"
echo "  4. 에러율 (Bar chart)"
echo "  5. HTTP 상태 코드 분포 (Donut chart)"
echo "  6. 서비스별 요청 처리량 (Stacked bar)"
echo "  7. 디스크 사용량 (Metric)"
echo "  8. 네트워크 처리량 (Area chart)"
echo "  9. 로거별 메시지 분포 (Data table)"
echo ""
echo "Note: System metrics require Metricbeat or similar agent"
echo "Install Metricbeat: https://www.elastic.co/beats/metricbeat"
