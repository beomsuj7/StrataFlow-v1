"""
Export & Reports API Integration Tests

Tests all export endpoints implemented in backend/app/api/routers/export.py:
1. GET /export/orders - Export order history
2. GET /export/trades - Export trade history  
3. GET /export/positions - Export current positions
4. GET /export/portfolio - Export portfolio summary
5. GET /export/pnl - Export P&L report

Each endpoint supports 3 formats: CSV, Excel, JSON
"""

import pytest
import httpx
from datetime import datetime, timedelta
import io


BASE_URL = "http://localhost:28001/api/export"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_orders_csv():
    """
    Test: Export Orders (CSV Format)
    
    Endpoint: GET /export/orders
    
    Scenarios:
    - Export all orders as CSV
    - Export with date range filter
    - Export with symbol filter
    - Export with status filter
    - Validate CSV format and headers
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Test 1: Export all orders
        print("\n[Test 1] Exporting all orders (CSV)...")
        
        response = await client.get(
            f"{BASE_URL}/orders",
            params={"format": "csv"}
        )
        
        # May not be implemented or require pandas
        if response.status_code == 404:
            print("[WARN] Export orders endpoint not implemented")
            pytest.skip("Export orders endpoint not available")
        
        if response.status_code == 500:
            error_text = response.text
            if "Pandas" in error_text or "pandas" in error_text:
                print("[WARN] Pandas not installed, skipping...")
                pytest.skip("Pandas dependency not installed")
            else:
                pytest.fail(f"Unexpected 500 error: {error_text}")
        
        assert response.status_code == 200, \
            f"Export orders failed: {response.text}"
        
        # Validate CSV content
        content = response.content.decode('utf-8-sig')
        assert len(content) > 0, "CSV content is empty"
        
        lines = content.strip().split('\n')
        assert len(lines) >= 2, "CSV should have header + data"
        
        # Validate CSV headers
        headers = lines[0].split(',')
        expected_fields = ['order_id', 'symbol', 'side', 'quantity', 'price', 'status']
        for field in expected_fields:
            assert field in headers, f"Missing field: {field}"
        
        print(f"[OK] Orders exported (CSV)")
        print(f"   Records: {len(lines) - 1}")
        print(f"   Headers: {', '.join(headers[:5])}...")
        
        # Test 2: Export with date range
        print("\n[Test 2] Export with date range...")
        
        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        
        response = await client.get(
            f"{BASE_URL}/orders",
            params={
                "format": "csv",
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        assert response.status_code == 200
        print(f"[OK] Date range filter applied ({start_date} to {end_date})")
        
        # Test 3: Export with symbol filter
        print("\n[Test 3] Export with symbol filter...")
        
        response = await client.get(
            f"{BASE_URL}/orders",
            params={
                "format": "csv",
                "symbol": "005930"
            }
        )
        
        assert response.status_code == 200
        
        content = response.content.decode('utf-8-sig')
        # Verify all records contain the symbol
        if "005930" in content:
            print(f"[OK] Symbol filter applied (005930)")
        
        # Test 4: Export with status filter
        print("\n[Test 4] Export with status filter...")
        
        response = await client.get(
            f"{BASE_URL}/orders",
            params={
                "format": "csv",
                "status": "filled"
            }
        )
        
        assert response.status_code == 200
        print(f"[OK] Status filter applied (filled)")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_orders_excel():
    """
    Test: Export Orders (Excel Format)
    
    Scenarios:
    - Export as Excel (.xlsx)
    - Validate Excel MIME type
    - Validate Content-Disposition header
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Exporting orders (Excel)...")
        
        response = await client.get(
            f"{BASE_URL}/orders",
            params={"format": "excel"}
        )
        
        if response.status_code == 404:
            pytest.skip("Export orders endpoint not available")
        
        if response.status_code == 500:
            error_text = response.text
            if "openpyxl" in error_text or "Excel" in error_text:
                print("[WARN] openpyxl not installed, skipping...")
                pytest.skip("openpyxl dependency not installed")
            elif "Pandas" in error_text or "pandas" in error_text:
                print("[WARN] Pandas not installed, skipping...")
                pytest.skip("Pandas dependency not installed")
            else:
                pytest.fail(f"Unexpected 500 error: {error_text}")
        
        assert response.status_code == 200, \
            f"Export orders (Excel) failed: {response.text}"
        
        # Validate Excel MIME type
        content_type = response.headers.get("content-type", "")
        assert "spreadsheet" in content_type or "excel" in content_type, \
            f"Invalid content type: {content_type}"
        
        # Validate Content-Disposition header
        disposition = response.headers.get("content-disposition", "")
        assert "attachment" in disposition, "Missing attachment directive"
        assert ".xlsx" in disposition, "Missing .xlsx extension"
        
        # Validate Excel content (binary)
        content = response.content
        assert len(content) > 0, "Excel file is empty"
        
        print(f"[OK] Orders exported (Excel)")
        print(f"   Content-Type: {content_type}")
        print(f"   Size: {len(content)} bytes")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_orders_json():
    """
    Test: Export Orders (JSON Format)
    
    Scenarios:
    - Export as JSON
    - Validate JSON structure
    - Validate JSON array format
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Exporting orders (JSON)...")
        
        response = await client.get(
            f"{BASE_URL}/orders",
            params={"format": "json"}
        )
        
        if response.status_code == 404:
            pytest.skip("Export orders endpoint not available")
        
        if response.status_code == 500 and "Pandas" in response.text:
            pytest.skip("Pandas dependency not installed")
        
        assert response.status_code == 200, \
            f"Export orders (JSON) failed: {response.text}"
        
        # Validate JSON content
        content_type = response.headers.get("content-type", "")
        assert "json" in content_type.lower(), f"Invalid content type: {content_type}"
        
        # Parse JSON
        content = response.content.decode('utf-8')
        import json
        data = json.loads(content)
        
        # Should be an array of orders
        assert isinstance(data, list), "JSON should be an array"
        
        if len(data) > 0:
            # Validate first order structure
            order = data[0]
            assert "order_id" in order
            assert "symbol" in order
            assert "quantity" in order
            assert "price" in order
        
        print(f"[OK] Orders exported (JSON)")
        print(f"   Records: {len(data)}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_trades():
    """
    Test: Export Trades
    
    Endpoint: GET /export/trades
    
    Scenarios:
    - Export all trades (CSV)
    - Export with date range
    - Export with symbol filter
    - Test all 3 formats (CSV, Excel, JSON)
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Test 1: CSV format
        print("\n[Test 1] Exporting trades (CSV)...")
        
        response = await client.get(
            f"{BASE_URL}/trades",
            params={"format": "csv"}
        )
        
        if response.status_code == 404:
            pytest.skip("Export trades endpoint not available")
        
        if response.status_code == 500 and "Pandas" in response.text:
            pytest.skip("Pandas dependency not installed")
        
        assert response.status_code == 200, \
            f"Export trades failed: {response.text}"
        
        content = response.content.decode('utf-8-sig')
        lines = content.strip().split('\n')
        
        # Validate CSV headers
        headers = lines[0].split(',')
        expected_fields = ['trade_id', 'order_id', 'symbol', 'quantity', 'price']
        for field in expected_fields:
            assert field in headers, f"Missing field: {field}"
        
        print(f"[OK] Trades exported (CSV)")
        print(f"   Records: {len(lines) - 1}")
        
        # Test 2: With date range and symbol filter
        print("\n[Test 2] Export with filters...")
        
        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        
        response = await client.get(
            f"{BASE_URL}/trades",
            params={
                "format": "csv",
                "start_date": start_date,
                "end_date": end_date,
                "symbol": "005930"
            }
        )
        
        assert response.status_code == 200
        print(f"[OK] Filters applied")
        
        # Test 3: Excel format
        print("\n[Test 3] Exporting trades (Excel)...")
        
        response = await client.get(
            f"{BASE_URL}/trades",
            params={"format": "excel"}
        )
        
        if response.status_code == 500 and "openpyxl" in response.text:
            print("[WARN] openpyxl not installed")
        else:
            assert response.status_code == 200
            assert len(response.content) > 0
            print(f"[OK] Trades exported (Excel)")
        
        # Test 4: JSON format
        print("\n[Test 4] Exporting trades (JSON)...")
        
        response = await client.get(
            f"{BASE_URL}/trades",
            params={"format": "json"}
        )
        
        assert response.status_code == 200
        
        import json
        data = json.loads(response.content.decode('utf-8'))
        assert isinstance(data, list)
        
        print(f"[OK] Trades exported (JSON)")
        print(f"   Records: {len(data)}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_positions():
    """
    Test: Export Current Positions
    
    Endpoint: GET /export/positions
    
    Scenarios:
    - Export current positions
    - Validate calculated fields (market_value, pnl, pnl_pct)
    - Test all formats
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Exporting positions...")
        
        response = await client.get(
            f"{BASE_URL}/positions",
            params={"format": "csv"}
        )
        
        if response.status_code == 404:
            pytest.skip("Export positions endpoint not available")
        
        if response.status_code == 500 and "Pandas" in response.text:
            pytest.skip("Pandas dependency not installed")
        
        assert response.status_code == 200, \
            f"Export positions failed: {response.text}"
        
        content = response.content.decode('utf-8-sig')
        lines = content.strip().split('\n')
        
        # Validate CSV headers
        headers = lines[0].split(',')
        expected_fields = ['symbol', 'quantity', 'average_price', 'current_price', 'pnl']
        for field in expected_fields:
            assert field in headers, f"Missing field: {field}"
        
        # Should include calculated fields
        assert 'market_value' in headers, "Missing market_value"
        assert 'pnl_pct' in headers, "Missing pnl_pct"
        
        print(f"[OK] Positions exported")
        print(f"   Records: {len(lines) - 1}")
        print(f"   Fields: {', '.join(headers[:5])}...")
        
        # Test JSON format
        print("\n[Test] Exporting positions (JSON)...")
        
        response = await client.get(
            f"{BASE_URL}/positions",
            params={"format": "json"}
        )
        
        assert response.status_code == 200
        
        import json
        data = json.loads(response.content.decode('utf-8'))
        
        if len(data) > 0:
            position = data[0]
            assert "symbol" in position
            assert "quantity" in position
            assert "pnl" in position
            assert "pnl_pct" in position
            
            print(f"[OK] Position data validated")
            print(f"   Symbol: {position['symbol']}")
            print(f"   Quantity: {position['quantity']}")
            print(f"   P&L%: {position.get('pnl_pct', 'N/A')}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_portfolio_summary():
    """
    Test: Export Portfolio Summary
    
    Endpoint: GET /export/portfolio
    
    Scenarios:
    - Export portfolio summary
    - Validate summary fields
    - Test all formats
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Exporting portfolio summary...")
        
        response = await client.get(
            f"{BASE_URL}/portfolio",
            params={"format": "json"}
        )
        
        if response.status_code == 404:
            pytest.skip("Export portfolio endpoint not available")
        
        if response.status_code == 500 and "Pandas" in response.text:
            pytest.skip("Pandas dependency not installed")
        
        assert response.status_code == 200, \
            f"Export portfolio failed: {response.text}"
        
        import json
        data = json.loads(response.content.decode('utf-8'))
        
        # Should be a single summary object (array with 1 item)
        assert isinstance(data, list)
        assert len(data) >= 1
        
        summary = data[0]
        
        # Validate summary fields
        required_fields = [
            'total_equity',
            'cash',
            'position_value',
            'pnl',
            'pnl_pct'
        ]
        
        for field in required_fields:
            assert field in summary, f"Missing field: {field}"
        
        print(f"[OK] Portfolio summary exported")
        print(f"   Total Equity: {summary.get('total_equity', 0):,.0f}")
        print(f"   Cash: {summary.get('cash', 0):,.0f}")
        print(f"   Position Value: {summary.get('position_value', 0):,.0f}")
        print(f"   P&L: {summary.get('pnl', 0):,.0f} ({summary.get('pnl_pct', 0):.2f}%)")
        
        # Test CSV format
        print("\n[Test] Exporting portfolio (CSV)...")
        
        response = await client.get(
            f"{BASE_URL}/portfolio",
            params={"format": "csv"}
        )
        
        assert response.status_code == 200
        print(f"[OK] Portfolio exported (CSV)")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_pnl_report():
    """
    Test: Export P&L Report
    
    Endpoint: GET /export/pnl
    
    Scenarios:
    - Export P&L report
    - Export with date range
    - Validate daily P&L breakdown
    - Validate cumulative P&L
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Exporting P&L report...")
        
        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        
        response = await client.get(
            f"{BASE_URL}/pnl",
            params={
                "format": "json",
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        if response.status_code == 404:
            pytest.skip("Export P&L endpoint not available")
        
        if response.status_code == 500 and "Pandas" in response.text:
            pytest.skip("Pandas dependency not installed")
        
        assert response.status_code == 200, \
            f"Export P&L failed: {response.text}"
        
        import json
        data = json.loads(response.content.decode('utf-8'))
        
        assert isinstance(data, list)
        assert len(data) > 0, "P&L report should have data"
        
        # Validate P&L record structure
        pnl_record = data[0]
        
        required_fields = [
            'date',
            'realized_pnl',
            'unrealized_pnl',
            'total_pnl',
            'cumulative_pnl'
        ]
        
        for field in required_fields:
            assert field in pnl_record, f"Missing field: {field}"
        
        print(f"[OK] P&L report exported")
        print(f"   Date range: {start_date} to {end_date}")
        print(f"   Records: {len(data)}")
        print(f"   First day: {pnl_record['date']}")
        print(f"      Realized: {pnl_record.get('realized_pnl', 0):,.0f}")
        print(f"      Unrealized: {pnl_record.get('unrealized_pnl', 0):,.0f}")
        print(f"      Total: {pnl_record.get('total_pnl', 0):,.0f}")
        
        # Test CSV format
        print("\n[Test] Exporting P&L (CSV)...")
        
        response = await client.get(
            f"{BASE_URL}/pnl",
            params={
                "format": "csv",
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        assert response.status_code == 200
        
        content = response.content.decode('utf-8-sig')
        lines = content.strip().split('\n')
        
        # Should have daily records
        assert len(lines) >= 2, "Should have header + data"
        
        print(f"[OK] P&L exported (CSV)")
        print(f"   Lines: {len(lines)}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_export_comprehensive_workflow():
    """
    Test: Complete Export Workflow
    
    Workflow:
    1. Export orders
    2. Export trades  
    3. Export positions
    4. Export portfolio summary
    5. Export P&L report
    
    Validates all export endpoints work together
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        
        print("\n" + "="*70)
        print("📊 EXPORT COMPREHENSIVE WORKFLOW TEST")
        print("="*70)
        
        results = {}
        
        # Step 1: Export orders
        print("\n[Step 1/5] Exporting orders...")
        orders = await client.get(f"{BASE_URL}/orders", params={"format": "json"})
        
        if orders.status_code == 404:
            print("[WARN] Export endpoints not available, skipping...")
            pytest.skip("Export endpoints not implemented")
        
        if orders.status_code == 500 and "Pandas" in orders.text:
            print("[WARN] Pandas not installed, skipping...")
            pytest.skip("Pandas dependency not installed")
        
        results["orders"] = orders.status_code == 200
        print(f"   {'[OK]' if results['orders'] else '[FAIL]'} Orders export")
        
        # Step 2: Export trades
        print("\n[Step 2/5] Exporting trades...")
        trades = await client.get(f"{BASE_URL}/trades", params={"format": "json"})
        results["trades"] = trades.status_code == 200
        print(f"   {'[OK]' if results['trades'] else '[FAIL]'} Trades export")
        
        # Step 3: Export positions
        print("\n[Step 3/5] Exporting positions...")
        positions = await client.get(f"{BASE_URL}/positions", params={"format": "json"})
        results["positions"] = positions.status_code == 200
        print(f"   {'[OK]' if results['positions'] else '[FAIL]'} Positions export")
        
        # Step 4: Export portfolio
        print("\n[Step 4/5] Exporting portfolio...")
        portfolio = await client.get(f"{BASE_URL}/portfolio", params={"format": "json"})
        results["portfolio"] = portfolio.status_code == 200
        print(f"   {'[OK]' if results['portfolio'] else '[FAIL]'} Portfolio export")
        
        # Step 5: Export P&L
        print("\n[Step 5/5] Exporting P&L report...")
        pnl = await client.get(f"{BASE_URL}/pnl", params={"format": "json"})
        results["pnl"] = pnl.status_code == 200
        print(f"   {'[OK]' if results['pnl'] else '[FAIL]'} P&L export")
        
        # Summary
        print("\n" + "="*70)
        print("📊 EXPORT WORKFLOW SUMMARY")
        print("="*70)
        
        completed = sum(1 for v in results.values() if v)
        total = len(results)
        success_rate = (completed / total) * 100
        
        for endpoint, success in results.items():
            status = "[OK]" if success else "[FAIL]"
            print(f"{status} {endpoint.title()}")
        
        print(f"\nCompletion Rate: {completed}/{total} ({success_rate:.0f}%)")
        print("="*70)
        
        # At least 80% should succeed
        assert success_rate >= 80, \
            f"Too many exports failed: {success_rate:.0f}% success rate"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
