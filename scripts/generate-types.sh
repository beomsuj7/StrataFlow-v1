#!/bin/bash
#
# Generate TypeScript types from OpenAPI schema
# Requires: openapi-typescript
# Install: npm install -g openapi-typescript
#

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")"
FRONTEND_DIR="$(dirname "$BACKEND_DIR")/frontend"

echo "🔄 Exporting OpenAPI schema from FastAPI..."
cd "$BACKEND_DIR"
python3 scripts/export_openapi.py

echo ""
echo "🔄 Generating TypeScript types..."
cd "$FRONTEND_DIR"

# Check if openapi-typescript is installed
if ! command -v openapi-typescript &> /dev/null; then
    echo "[WARN]  openapi-typescript not found. Installing..."
    npm install -g openapi-typescript
fi

# Generate TypeScript types
openapi-typescript "$BACKEND_DIR/openapi.json" \
    --output src/types/api-generated.ts \
    --export-type \
    --alphabetize

echo ""
echo "[OK] TypeScript types generated at: frontend/src/types/api-generated.ts"
echo ""
echo "📝 Usage in frontend:"
echo "   import type { paths, components } from '@/types/api-generated'"
echo "   type StockQuote = components['schemas']['StockQuoteResponse']"
