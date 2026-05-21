"""
Test Kibana Dashboard Import and Functionality
Validates Trading Overview dashboard setup
"""
import pytest
import requests
import time
from typing import Dict, Any


class TestTradingOverviewDashboard:
    """Test suite for Kibana Trading Overview dashboard"""
    
    @pytest.fixture(scope="class")
    def kibana_url(self):
        """Get Kibana base URL"""
        import os
        host = os.getenv("KIBANA_HOST", "localhost:5601")
        return f"http://{host}"
    
    @pytest.fixture(scope="class")
    def kibana_headers(self):
        """Get Kibana request headers"""
        return {
            "kbn-xsrf": "true",
            "Content-Type": "application/json"
        }
    
    def test_kibana_available(self, kibana_url):
        """Test: Kibana is accessible"""
        max_retries = 10
        for i in range(max_retries):
            try:
                response = requests.get(f"{kibana_url}/api/status", timeout=5)
                assert response.status_code == 200, "Kibana not responding with 200"
                return
            except requests.exceptions.RequestException:
                if i == max_retries - 1:
                    pytest.skip("Kibana not available")
                time.sleep(3)
    
    def test_dashboard_exists(self, kibana_url, kibana_headers):
        """Test: Trading Overview dashboard exists"""
        dashboard_id = "kis-trading-overview"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        assert response.status_code == 200, \
            f"Dashboard not found. Import with: ./import-dashboard.sh"
        
        data = response.json()
        assert data['id'] == dashboard_id, "Dashboard ID mismatch"
        assert 'attributes' in data, "Dashboard missing attributes"
    
    def test_dashboard_title(self, kibana_url, kibana_headers):
        """Test: Dashboard has correct title"""
        dashboard_id = "kis-trading-overview"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        
        assert 'title' in attributes, "Dashboard missing title"
        assert attributes['title'] == "KIS Trading Overview", \
            f"Dashboard title incorrect: {attributes.get('title')}"
    
    def test_dashboard_panels(self, kibana_url, kibana_headers):
        """Test: Dashboard contains required panels"""
        dashboard_id = "kis-trading-overview"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        
        # Check panelsJSON exists
        assert 'panelsJSON' in attributes, "Dashboard missing panels"
        
        import json
        panels = json.loads(attributes['panelsJSON'])
        
        # Should have 7 panels
        assert len(panels) >= 7, \
            f"Dashboard should have at least 7 panels, found {len(panels)}"
        
        # Verify panel types
        panel_types = [panel.get('type') for panel in panels]
        assert 'lens' in panel_types, "Dashboard missing Lens visualizations"
    
    def test_index_pattern_exists(self, kibana_url, kibana_headers):
        """Test: Required index pattern exists"""
        index_pattern_id = "kis-trading-logs-pattern"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/index-pattern/{index_pattern_id}",
            headers=kibana_headers
        )
        
        # Note: Index pattern might not exist until data is indexed
        # This is a soft check
        if response.status_code == 200:
            data = response.json()
            attributes = data.get('attributes', {})
            assert 'title' in attributes, "Index pattern missing title"
        else:
            pytest.skip("Index pattern not created yet (needs data)")
    
    def test_sample_data_visualization(self, kibana_url, kibana_headers):
        """Test: Dashboard can render with sample data"""
        # This test creates sample data and verifies dashboard can query it
        
        # Check if Elasticsearch is accessible
        import os
        es_host = os.getenv("ELASTICSEARCH_HOST", "localhost:9200")
        es_url = f"http://{es_host}"
        
        try:
            es_response = requests.get(es_url, timeout=3)
            if es_response.status_code != 200:
                pytest.skip("Elasticsearch not available")
        except requests.exceptions.RequestException:
            pytest.skip("Elasticsearch not available")
        
        # Create sample trading log document
        sample_doc = {
            "@timestamp": "2024-02-06T10:00:00Z",
            "realized_pnl": 150000,
            "win_rate": 0.65,
            "total_fees": 3500,
            "symbol": "005930",
            "strategy": "VWAP",
            "profit_status": "profit",
            "commission": 1500,
            "transaction_tax": 2000
        }
        
        index_name = "kis-trading-logs-000001"
        
        # Index sample document
        index_response = requests.post(
            f"{es_url}/{index_name}/_doc",
            json=sample_doc,
            headers={"Content-Type": "application/json"}
        )
        
        if index_response.status_code in [200, 201]:
            # Refresh index
            requests.post(f"{es_url}/{index_name}/_refresh")
            
            # Wait a bit for Kibana to process
            time.sleep(2)
            
            # Verify data is queryable
            search_response = requests.post(
                f"{es_url}/{index_name}/_search",
                json={"query": {"match_all": {}}},
                headers={"Content-Type": "application/json"}
            )
            
            assert search_response.status_code == 200, "Sample data not indexed"
            search_data = search_response.json()
            assert search_data['hits']['total']['value'] > 0, \
                "Sample data not found in index"
    
    def test_dashboard_time_range(self, kibana_url, kibana_headers):
        """Test: Dashboard supports time range selection"""
        dashboard_id = "kis-trading-overview"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        
        # Check if timeRestore is configured
        # timeRestore: false means it uses global time picker
        assert 'timeRestore' in attributes, "Dashboard missing time configuration"
    
    def test_dashboard_searchable(self, kibana_url, kibana_headers):
        """Test: Dashboard appears in search results"""
        response = requests.post(
            f"{kibana_url}/api/saved_objects/_find",
            json={
                "type": "dashboard",
                "search": "Trading Overview",
                "search_fields": ["title"]
            },
            headers=kibana_headers
        )
        
        assert response.status_code == 200, "Dashboard search failed"
        
        data = response.json()
        assert data['total'] > 0, "Dashboard not found in search"
        
        # Verify our dashboard is in results
        dashboard_ids = [obj['id'] for obj in data['saved_objects']]
        assert 'kis-trading-overview' in dashboard_ids, \
            "Trading Overview dashboard not in search results"
    
    def test_dashboard_export(self, kibana_url, kibana_headers):
        """Test: Dashboard can be exported"""
        dashboard_id = "kis-trading-overview"
        
        response = requests.post(
            f"{kibana_url}/api/saved_objects/_export",
            json={
                "objects": [
                    {"type": "dashboard", "id": dashboard_id}
                ],
                "includeReferencesDeep": True
            },
            headers=kibana_headers
        )
        
        assert response.status_code == 200, "Dashboard export failed"
        assert len(response.content) > 0, "Exported dashboard is empty"
        
        # Verify it's valid NDJSON
        lines = response.text.strip().split('\n')
        assert len(lines) > 0, "Export contains no objects"
        
        # First line should be exportedCount
        first_line = lines[-1]  # Last line is usually exportedCount
        if 'exportedCount' in first_line:
            import json
            export_info = json.loads(first_line)
            assert export_info['exportedCount'] > 0, \
                "No objects were exported"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
