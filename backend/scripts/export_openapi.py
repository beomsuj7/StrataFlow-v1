#!/usr/bin/env python3
"""
Export OpenAPI Schema from FastAPI
Generates openapi.json file for frontend type generation
"""
import json
import sys
from pathlib import Path

from app.api.main import app


def export_openapi_schema():
    """Export OpenAPI schema to JSON file"""
    schema = app.openapi()
    
    output_path = Path(__file__).parent.parent / "openapi.json"
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)
    
    print(f"[OK] OpenAPI schema exported to: {output_path}")
    print(f"📊 Endpoints: {len(schema.get('paths', {}))}")
    print(f"📦 Components: {len(schema.get('components', {}).get('schemas', {}))}")
    
    return output_path


if __name__ == "__main__":
    try:
        export_openapi_schema()
    except Exception as e:
        print(f"[FAIL] Failed to export OpenAPI schema: {e}")
        sys.exit(1)
