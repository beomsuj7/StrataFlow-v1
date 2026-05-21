#!/bin/bash
# Setup Elasticsearch Machine Learning Jobs for Anomaly Detection

set -e

ELASTICSEARCH_HOST="${ELASTICSEARCH_HOST:-localhost:9200}"

echo "=================================================="
echo "Elasticsearch ML Jobs Setup: Anomaly Detection"
echo "=================================================="
echo "Target: http://${ELASTICSEARCH_HOST}"
echo ""

# Wait for Elasticsearch to be ready
echo "[1/7] Waiting for Elasticsearch..."
MAX_RETRIES=30
RETRY_COUNT=0

until curl -s "http://${ELASTICSEARCH_HOST}/_cluster/health" > /dev/null 2>&1; do
    RETRY_COUNT=$((RETRY_COUNT + 1))
    if [ $RETRY_COUNT -ge $MAX_RETRIES ]; then
        echo "  [FAIL] Elasticsearch not ready after ${MAX_RETRIES} attempts"
        exit 1
    fi
    echo "  Elasticsearch not ready, retrying in 5 seconds... (${RETRY_COUNT}/${MAX_RETRIES})"
    sleep 5
done
echo "  [OK] Elasticsearch is ready"

# Check ML license
echo ""
echo "[2/7] Checking ML license..."
LICENSE_CHECK=$(curl -s "http://${ELASTICSEARCH_HOST}/_license" | grep -o '"type":"[^"]*"' || echo "unknown")
echo "  License: $LICENSE_CHECK"

if echo "$LICENSE_CHECK" | grep -q "basic"; then
    echo "  [WARN] Warning: Basic license detected. ML features require Trial/Platinum/Enterprise license."
    echo "  You can start a 30-day trial with: POST _license/start_trial?acknowledge=true"
fi

# Create error detection ML job
echo ""
echo "[3/7] Creating error detection ML job..."
ERROR_JOB_ID="kis-error-detection"

# Delete existing job if present
curl -s -X DELETE "http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/${ERROR_JOB_ID}?force=true" > /dev/null 2>&1 || true

# Create job
ERROR_JOB_RESPONSE=$(curl -s -X PUT "http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/${ERROR_JOB_ID}" \
  -H "Content-Type: application/json" \
  -d @ml-job-error-detection.json)

if echo "$ERROR_JOB_RESPONSE" | grep -q '"acknowledged":true\|"job_id":"'$ERROR_JOB_ID'"'; then
    echo "  [OK] Error detection job created: ${ERROR_JOB_ID}"
else
    echo "  [FAIL] Failed to create error detection job"
    echo "  Response: $ERROR_JOB_RESPONSE"
fi

# Create latency detection ML job
echo ""
echo "[4/7] Creating latency detection ML job..."
LATENCY_JOB_ID="kis-latency-detection"

# Delete existing job if present
curl -s -X DELETE "http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/${LATENCY_JOB_ID}?force=true" > /dev/null 2>&1 || true

# Create job
LATENCY_JOB_RESPONSE=$(curl -s -X PUT "http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/${LATENCY_JOB_ID}" \
  -H "Content-Type: application/json" \
  -d @ml-job-latency-detection.json)

if echo "$LATENCY_JOB_RESPONSE" | grep -q '"acknowledged":true\|"job_id":"'$LATENCY_JOB_ID'"'; then
    echo "  [OK] Latency detection job created: ${LATENCY_JOB_ID}"
else
    echo "  [FAIL] Failed to create latency detection job"
    echo "  Response: $LATENCY_JOB_RESPONSE"
fi

# Create error detection datafeed
echo ""
echo "[5/7] Creating error detection datafeed..."
ERROR_DATAFEED_ID="datafeed-${ERROR_JOB_ID}"

# Delete existing datafeed if present
curl -s -X DELETE "http://${ELASTICSEARCH_HOST}/_ml/datafeeds/${ERROR_DATAFEED_ID}?force=true" > /dev/null 2>&1 || true

# Create datafeed
ERROR_DATAFEED_RESPONSE=$(curl -s -X PUT "http://${ELASTICSEARCH_HOST}/_ml/datafeeds/${ERROR_DATAFEED_ID}" \
  -H "Content-Type: application/json" \
  -d "$(cat ml-datafeed-error-detection.json | jq '. + {job_id: "'$ERROR_JOB_ID'"}')")

if echo "$ERROR_DATAFEED_RESPONSE" | grep -q '"datafeed_id":"'$ERROR_DATAFEED_ID'"'; then
    echo "  [OK] Error detection datafeed created: ${ERROR_DATAFEED_ID}"
else
    echo "  [FAIL] Failed to create error detection datafeed"
    echo "  Response: $ERROR_DATAFEED_RESPONSE"
fi

# Create latency detection datafeed
echo ""
echo "[6/7] Creating latency detection datafeed..."
LATENCY_DATAFEED_ID="datafeed-${LATENCY_JOB_ID}"

# Delete existing datafeed if present
curl -s -X DELETE "http://${ELASTICSEARCH_HOST}/_ml/datafeeds/${LATENCY_DATAFEED_ID}?force=true" > /dev/null 2>&1 || true

# Create datafeed
LATENCY_DATAFEED_RESPONSE=$(curl -s -X PUT "http://${ELASTICSEARCH_HOST}/_ml/datafeeds/${LATENCY_DATAFEED_ID}" \
  -H "Content-Type: application/json" \
  -d "$(cat ml-datafeed-latency-detection.json | jq '. + {job_id: "'$LATENCY_JOB_ID'"}')")

if echo "$LATENCY_DATAFEED_RESPONSE" | grep -q '"datafeed_id":"'$LATENCY_DATAFEED_ID'"'; then
    echo "  [OK] Latency detection datafeed created: ${LATENCY_DATAFEED_ID}"
else
    echo "  [FAIL] Failed to create latency detection datafeed"
    echo "  Response: $LATENCY_DATAFEED_RESPONSE"
fi

# Verify jobs
echo ""
echo "[7/7] Verifying ML jobs..."
JOBS_LIST=$(curl -s "http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/_all" | jq -r '.jobs[].job_id' 2>/dev/null || echo "")

if echo "$JOBS_LIST" | grep -q "$ERROR_JOB_ID"; then
    echo "  [OK] Error detection job verified"
else
    echo "  [WARN] Error detection job not found"
fi

if echo "$JOBS_LIST" | grep -q "$LATENCY_JOB_ID"; then
    echo "  [OK] Latency detection job verified"
else
    echo "  [WARN] Latency detection job not found"
fi

echo ""
echo "=================================================="
echo "ML Jobs setup completed!"
echo "=================================================="
echo "Created jobs:"
echo "  1. ${ERROR_JOB_ID} - Error rate spike detection"
echo "  2. ${LATENCY_JOB_ID} - API latency anomaly detection"
echo ""
echo "To start jobs:"
echo "  curl -X POST \"http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/${ERROR_JOB_ID}/_open\""
echo "  curl -X POST \"http://${ELASTICSEARCH_HOST}/_ml/datafeeds/${ERROR_DATAFEED_ID}/_start\""
echo ""
echo "  curl -X POST \"http://${ELASTICSEARCH_HOST}/_ml/anomaly_detectors/${LATENCY_JOB_ID}/_open\""
echo "  curl -X POST \"http://${ELASTICSEARCH_HOST}/_ml/datafeeds/${LATENCY_DATAFEED_ID}/_start\""
echo ""
echo "View results in Kibana:"
echo "  http://localhost:5601/app/ml/jobs"
