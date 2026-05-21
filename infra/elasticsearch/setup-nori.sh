#!/bin/bash
# Elasticsearch Nori Analyzer Setup Script
# Configures Korean morphological analyzer for news/SNS content indexing

set -e

ELASTICSEARCH_HOST="${ELASTICSEARCH_HOST:-localhost:9200}"
NEWS_INDEX="kis-trading-news"

echo "=================================================="
echo "Elasticsearch Nori Analyzer Setup"
echo "=================================================="
echo "Target: http://${ELASTICSEARCH_HOST}"
echo "Index: ${NEWS_INDEX}"
echo ""

# Wait for Elasticsearch to be ready
echo "[1/4] Waiting for Elasticsearch..."
until curl -s "http://${ELASTICSEARCH_HOST}/_cluster/health" > /dev/null 2>&1; do
    echo "  Elasticsearch not ready, retrying in 5 seconds..."
    sleep 5
done
echo "  [OK] Elasticsearch is ready"

# Check if Nori plugin is installed
echo ""
echo "[2/4] Checking Nori plugin..."
NORI_INSTALLED=$(curl -s "http://${ELASTICSEARCH_HOST}/_nodes/plugins" | grep -c "analysis-nori" || true)
if [ "$NORI_INSTALLED" -eq 0 ]; then
    echo "  [FAIL] Nori plugin not installed"
    echo "  Please install with: bin/elasticsearch-plugin install analysis-nori"
    exit 1
else
    echo "  [OK] Nori plugin is installed"
fi

# Delete existing index if exists (for development only)
echo ""
echo "[3/4] Preparing index..."
INDEX_EXISTS=$(curl -s -o /dev/null -w "%{http_code}" "http://${ELASTICSEARCH_HOST}/${NEWS_INDEX}")
if [ "$INDEX_EXISTS" -eq 200 ]; then
    echo "  Index already exists. Delete it? (y/N)"
    read -r response
    if [[ "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
        curl -X DELETE "http://${ELASTICSEARCH_HOST}/${NEWS_INDEX}"
        echo "  [OK] Existing index deleted"
    else
        echo "  Keeping existing index"
    fi
fi

# Create index with Nori analyzer
echo ""
echo "[4/4] Creating index with Nori analyzer..."
curl -X PUT "http://${ELASTICSEARCH_HOST}/${NEWS_INDEX}" \
  -H 'Content-Type: application/json' \
  -d @news-mapping-nori.json

if [ $? -eq 0 ]; then
    echo "  [OK] Index created successfully with Nori analyzer"
else
    echo "  [FAIL] Failed to create index"
    exit 1
fi

# Test analyzer
echo ""
echo "Testing Nori analyzer..."
TEST_TEXT="삼성전자 주가가 오늘 5% 상승했습니다"
echo "Test text: ${TEST_TEXT}"

RESULT=$(curl -s -X POST "http://${ELASTICSEARCH_HOST}/${NEWS_INDEX}/_analyze" \
  -H 'Content-Type: application/json' \
  -d '{
    "analyzer": "nori_analyzer",
    "text": "'"${TEST_TEXT}"'"
  }')

echo "Tokens:"
echo "$RESULT" | grep -o '"token":"[^"]*"' | sed 's/"token":"\([^"]*\)"/  - \1/'

echo ""
echo "=================================================="
echo "Setup completed successfully!"
echo "=================================================="
echo "Index: ${NEWS_INDEX}"
echo "Analyzer: nori_analyzer"
echo ""
echo "Test query:"
echo "curl -X GET \"http://${ELASTICSEARCH_HOST}/${NEWS_INDEX}/_search\" \\"
echo "  -H 'Content-Type: application/json' \\"
echo "  -d '{\"query\": {\"match\": {\"title\": \"삼성전자 주가\"}}}'"
