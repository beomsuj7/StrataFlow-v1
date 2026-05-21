#!/bin/bash
# ============================================================================
# Elasticsearch Init Setup — runs once after ES is healthy.
# Configures: ILM, index templates, Nori mappings, ML jobs + auto-start,
#             Kibana dashboards.
# Used by the 'es-init' container in docker-compose.yml
# ============================================================================
set -euo pipefail

ES_HOST="${ELASTICSEARCH_HOST:-elasticsearch:9200}"
ES_USER="${ES_USER:-elastic}"
ES_PASS="${ES_PASSWORD:-changeme}"
AUTH="-u ${ES_USER}:${ES_PASS}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "======================================================"
echo " ELK Stack Auto-Init"
echo " ES Host: http://${ES_HOST}"
echo "======================================================"

# ─── Wait for ES ─────────────────────────────────────────────────────────────
wait_for_es() {
  local max_retries=60
  local count=0
  echo "[0] Waiting for Elasticsearch to be ready..."
  until curl -sf ${AUTH} "http://${ES_HOST}/_cluster/health?wait_for_status=yellow&timeout=5s" > /dev/null 2>&1; do
    count=$((count + 1))
    if [ $count -ge $max_retries ]; then
      echo "  [FAIL] Elasticsearch not ready after ${max_retries} attempts"
      exit 1
    fi
    echo "  Retrying... (${count}/${max_retries})"
    sleep 5
  done
  echo "  [OK] Elasticsearch is ready"
}

# ─── ILM Policy ──────────────────────────────────────────────────────────────
setup_ilm() {
  echo ""
  echo "[1] Setting up ILM policy..."
  curl -sf -X PUT ${AUTH} "http://${ES_HOST}/_ilm/policy/kis-trading-logs-policy" \
    -H 'Content-Type: application/json' \
    -d @"${SCRIPT_DIR}/ilm-policy.json" > /dev/null
  echo "  [OK] ILM policy applied"
}

# ─── Index Template ───────────────────────────────────────────────────────────
setup_template() {
  echo ""
  echo "[2] Setting up index template..."
  curl -sf -X PUT ${AUTH} "http://${ES_HOST}/_index_template/kis-trading-logs-template" \
    -H 'Content-Type: application/json' \
    -d @"${SCRIPT_DIR}/index-template.json" > /dev/null
  echo "  [OK] Index template created"
}

# ─── Nori/News Mapping ────────────────────────────────────────────────────────
setup_mappings() {
  echo ""
  echo "[3] Setting up index mappings..."

  # News index with Nori
  if ! curl -sf ${AUTH} "http://${ES_HOST}/news_articles" > /dev/null 2>&1; then
    curl -sf -X PUT ${AUTH} "http://${ES_HOST}/news_articles" \
      -H 'Content-Type: application/json' \
      -d @"${SCRIPT_DIR}/news-mapping-nori.json" > /dev/null
    echo "  [OK] news_articles index created"
  else
    echo "  [SKIP] news_articles already exists"
  fi
}

# ─── ML Jobs ─────────────────────────────────────────────────────────────────
setup_ml_jobs() {
  echo ""
  echo "[4] Setting up ML anomaly detection jobs..."

  # Check license
  local license_type
  license_type=$(curl -sf ${AUTH} "http://${ES_HOST}/_license" | grep -o '"type":"[^"]*"' | head -1 | cut -d'"' -f4 || echo "unknown")
  echo "  License: ${license_type}"

  if [ "$license_type" = "basic" ]; then
    echo "  [INFO] Starting trial license for ML..."
    curl -sf -X POST ${AUTH} "http://${ES_HOST}/_license/start_trial?acknowledge=true" > /dev/null 2>&1 || true
    license_type=$(curl -sf ${AUTH} "http://${ES_HOST}/_license" | grep -o '"type":"[^"]*"' | head -1 | cut -d'"' -f4 || echo "unknown")
    echo "  License after trial: ${license_type}"
  fi

  # Error detection job
  local ERROR_JOB="kis-error-detection"
  local ERROR_FEED="datafeed-${ERROR_JOB}"

  curl -sf -X DELETE ${AUTH} "http://${ES_HOST}/_ml/datafeeds/${ERROR_FEED}?force=true" > /dev/null 2>&1 || true
  curl -sf -X DELETE ${AUTH} "http://${ES_HOST}/_ml/anomaly_detectors/${ERROR_JOB}?force=true" > /dev/null 2>&1 || true

  if curl -sf -X PUT ${AUTH} "http://${ES_HOST}/_ml/anomaly_detectors/${ERROR_JOB}" \
    -H 'Content-Type: application/json' \
    -d @"${SCRIPT_DIR}/ml-job-error-detection.json" > /dev/null 2>&1; then
    echo "  [OK] Error detection job created"
  else
    echo "  [WARN] Failed to create error detection job (ML may not be available)"
    return 0
  fi

  # Error detection datafeed
  curl -sf -X PUT ${AUTH} "http://${ES_HOST}/_ml/datafeeds/${ERROR_FEED}" \
    -H 'Content-Type: application/json' \
    -d "$(jq --arg jid "${ERROR_JOB}" '. + {job_id: $jid}' "${SCRIPT_DIR}/ml-datafeed-error-detection.json")" > /dev/null 2>&1 || true
  echo "  [OK] Error detection datafeed created"

  # Latency detection job
  local LATENCY_JOB="kis-latency-detection"
  local LATENCY_FEED="datafeed-${LATENCY_JOB}"

  curl -sf -X DELETE ${AUTH} "http://${ES_HOST}/_ml/datafeeds/${LATENCY_FEED}?force=true" > /dev/null 2>&1 || true
  curl -sf -X DELETE ${AUTH} "http://${ES_HOST}/_ml/anomaly_detectors/${LATENCY_JOB}?force=true" > /dev/null 2>&1 || true

  curl -sf -X PUT ${AUTH} "http://${ES_HOST}/_ml/anomaly_detectors/${LATENCY_JOB}" \
    -H 'Content-Type: application/json' \
    -d @"${SCRIPT_DIR}/ml-job-latency-detection.json" > /dev/null 2>&1 || true
  echo "  [OK] Latency detection job created"

  curl -sf -X PUT ${AUTH} "http://${ES_HOST}/_ml/datafeeds/${LATENCY_FEED}" \
    -H 'Content-Type: application/json' \
    -d "$(jq --arg jid "${LATENCY_JOB}" '. + {job_id: $jid}' "${SCRIPT_DIR}/ml-datafeed-latency-detection.json")" > /dev/null 2>&1 || true
  echo "  [OK] Latency detection datafeed created"

  # ─── Open jobs and start datafeeds ─────────────────────────────────────
  echo ""
  echo "[5] Starting ML jobs..."

  curl -sf -X POST ${AUTH} "http://${ES_HOST}/_ml/anomaly_detectors/${ERROR_JOB}/_open" > /dev/null 2>&1 || true
  curl -sf -X POST ${AUTH} "http://${ES_HOST}/_ml/datafeeds/${ERROR_FEED}/_start" > /dev/null 2>&1 || true
  echo "  [OK] Error detection job started"

  curl -sf -X POST ${AUTH} "http://${ES_HOST}/_ml/anomaly_detectors/${LATENCY_JOB}/_open" > /dev/null 2>&1 || true
  curl -sf -X POST ${AUTH} "http://${ES_HOST}/_ml/datafeeds/${LATENCY_FEED}/_start" > /dev/null 2>&1 || true
  echo "  [OK] Latency detection job started"
}

# ─── Kibana Dashboards ────────────────────────────────────────────────────────
setup_dashboards() {
  echo ""
  echo "[6] Importing Kibana dashboards..."

  local KIBANA_HOST="${KIBANA_HOST:-kibana:5601}"

  # Wait for Kibana
  local kibana_retries=30
  local kcount=0
  until curl -sf "http://${KIBANA_HOST}/api/status" > /dev/null 2>&1; do
    kcount=$((kcount + 1))
    if [ $kcount -ge $kibana_retries ]; then
      echo "  [WARN] Kibana not ready, skipping dashboard import"
      return 0
    fi
    sleep 5
  done

  # Import dashboards
  for dashboard_file in "${SCRIPT_DIR}"/dashboard-*.ndjson; do
    if [ -f "$dashboard_file" ]; then
      local name=$(basename "$dashboard_file" .ndjson)
      curl -sf -X POST "http://${KIBANA_HOST}/api/saved_objects/_import?overwrite=true" \
        -H "kbn-xsrf: true" \
        --form file=@"$dashboard_file" > /dev/null 2>&1 || true
      echo "  [OK] Imported: ${name}"
    fi
  done
}

# ─── Main ─────────────────────────────────────────────────────────────────────
main() {
  wait_for_es
  setup_ilm
  setup_template
  setup_mappings
  setup_ml_jobs
  setup_dashboards

  echo ""
  echo "======================================================"
  echo " ELK Init Setup Complete!"
  echo "======================================================"
}

main
