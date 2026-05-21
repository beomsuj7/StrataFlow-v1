#!/bin/bash
# Elasticsearch ILM Policy Setup Script
# Configures Index Lifecycle Management for automatic log rotation and deletion

set -e

ELASTICSEARCH_HOST="${ELASTICSEARCH_HOST:-localhost:9200}"
POLICY_NAME="kis-trading-logs-policy"
TEMPLATE_NAME="kis-trading-logs-template"
ALIAS_NAME="kis-trading-logs"

echo "=================================================="
echo "Elasticsearch ILM Policy Setup"
echo "=================================================="
echo "Target: http://${ELASTICSEARCH_HOST}"
echo "Policy: ${POLICY_NAME}"
echo "Template: ${TEMPLATE_NAME}"
echo ""

# Wait for Elasticsearch to be ready
echo "[1/5] Waiting for Elasticsearch..."
until curl -s "http://${ELASTICSEARCH_HOST}/_cluster/health" > /dev/null 2>&1; do
    echo "  Elasticsearch not ready, retrying in 5 seconds..."
    sleep 5
done
echo "  [OK] Elasticsearch is ready"

# Create ILM policy
echo ""
echo "[2/5] Creating ILM policy..."
curl -X PUT "http://${ELASTICSEARCH_HOST}/_ilm/policy/${POLICY_NAME}" \
  -H 'Content-Type: application/json' \
  -d @ilm-policy.json

if [ $? -eq 0 ]; then
    echo "  [OK] ILM policy created successfully"
else
    echo "  [FAIL] Failed to create ILM policy"
    exit 1
fi

# Create index template
echo ""
echo "[3/5] Creating index template..."
curl -X PUT "http://${ELASTICSEARCH_HOST}/_index_template/${TEMPLATE_NAME}" \
  -H 'Content-Type: application/json' \
  -d @index-template.json

if [ $? -eq 0 ]; then
    echo "  [OK] Index template created successfully"
else
    echo "  [FAIL] Failed to create index template"
    exit 1
fi

# Create initial index with alias
echo ""
echo "[4/5] Creating initial index..."
INITIAL_INDEX="${ALIAS_NAME}-000001"
curl -X PUT "http://${ELASTICSEARCH_HOST}/${INITIAL_INDEX}" \
  -H 'Content-Type: application/json' \
  -d '{
    "aliases": {
      "'${ALIAS_NAME}'": {
        "is_write_index": true
      }
    }
  }'

if [ $? -eq 0 ]; then
    echo "  [OK] Initial index created: ${INITIAL_INDEX}"
else
    echo "  [FAIL] Failed to create initial index"
    exit 1
fi

# Verify setup
echo ""
echo "[5/5] Verifying setup..."

# Check ILM policy
ILM_EXISTS=$(curl -s "http://${ELASTICSEARCH_HOST}/_ilm/policy/${POLICY_NAME}" | grep -c "\"name\" : \"${POLICY_NAME}\"" || true)
if [ "$ILM_EXISTS" -gt 0 ]; then
    echo "  [OK] ILM policy verified"
else
    echo "  [FAIL] ILM policy not found"
fi

# Check index template
TEMPLATE_EXISTS=$(curl -s "http://${ELASTICSEARCH_HOST}/_index_template/${TEMPLATE_NAME}" | grep -c "\"name\" : \"${TEMPLATE_NAME}\"" || true)
if [ "$TEMPLATE_EXISTS" -gt 0 ]; then
    echo "  [OK] Index template verified"
else
    echo "  [FAIL] Index template not found"
fi

# Check alias
ALIAS_EXISTS=$(curl -s "http://${ELASTICSEARCH_HOST}/_alias/${ALIAS_NAME}" | grep -c "\"${ALIAS_NAME}\"" || true)
if [ "$ALIAS_EXISTS" -gt 0 ]; then
    echo "  [OK] Alias verified: ${ALIAS_NAME}"
else
    echo "  [FAIL] Alias not found"
fi

echo ""
echo "=================================================="
echo "Setup Complete!"
echo "=================================================="
echo ""
echo "ILM Policy Configuration:"
echo "  - Hot phase: Rollover after 30 days or 50GB"
echo "  - Warm phase: After 30 days, shrink and forcemerge"
echo "  - Cold phase: After 60 days, set to read-only"
echo "  - Delete phase: After 90 days, delete index"
echo ""
echo "Write logs to: http://${ELASTICSEARCH_HOST}/${ALIAS_NAME}/_doc"
echo "View policy: http://${ELASTICSEARCH_HOST}/_ilm/policy/${POLICY_NAME}"
echo ""
echo "To check current indices:"
echo "  curl http://${ELASTICSEARCH_HOST}/_cat/indices?v"
echo ""
echo "To check ILM status:"
echo "  curl http://${ELASTICSEARCH_HOST}/_ilm/status"
echo ""
