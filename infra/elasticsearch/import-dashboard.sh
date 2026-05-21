#!/bin/bash
# Import KIS Trading Overview Dashboard to Kibana

set -e

KIBANA_HOST="${KIBANA_HOST:-localhost:5601}"
DASHBOARD_FILE="dashboard-trading-overview.ndjson"

echo "=================================================="
echo "Kibana Dashboard Import: Trading Overview"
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
DASHBOARD_CHECK=$(curl -s "http://${KIBANA_HOST}/api/saved_objects/dashboard/kis-trading-overview" \
  -H "kbn-xsrf: true" 2>/dev/null)

if echo "$DASHBOARD_CHECK" | grep -q '"id":"kis-trading-overview"'; then
    echo "  [OK] Dashboard verified"
else
    echo "  [WARN] Dashboard verification failed (may still work)"
fi

echo ""
echo "=================================================="
echo "Dashboard import completed!"
echo "=================================================="
echo "Access dashboard at:"
echo "http://${KIBANA_HOST}/app/dashboards#/view/kis-trading-overview"
echo ""
echo "Dashboard visualizations:"
echo "  1. 실현 손익 추이 (Line chart)"
echo "  2. 승률 (Metric)"
echo "  3. 누적 수수료 (Metric)"
echo "  4. 일별 거래 건수 (Bar chart)"
echo "  5. 손익 분포 (Donut chart)"
echo "  6. 종목별 수익률 (Horizontal bar)"
echo "  7. 전략별 성과 (Data table)"
