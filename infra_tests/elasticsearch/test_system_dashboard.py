"""
Test System Health Dashboard Import and Functionality
Validates Kibana dashboard for CPU, memory, API performance, error rate monitoring
"""
import pytest
import requests
import time
from typing import Dict, Any


class TestSystemHealthDashboard:
    """Test suite for Kibana System Health dashboard"""
    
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
        """Test: System Health dashboard exists"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        assert response.status_code == 200, \
            f"Dashboard not found. Import with: ./import-system-dashboard.sh"
        
        data = response.json()
        assert data['id'] == dashboard_id, "Dashboard ID mismatch"
        assert 'attributes' in data, "Dashboard missing attributes"
    
    def test_dashboard_title(self, kibana_url, kibana_headers):
        """Test: Dashboard has correct title"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        
        assert 'title' in attributes, "Dashboard missing title"
        assert attributes['title'] == "KIS System Health", \
            f"Dashboard title incorrect: {attributes.get('title')}"
    
    def test_dashboard_panels(self, kibana_url, kibana_headers):
        """Test: Dashboard contains required panels"""
        dashboard_id = "kis-system-health"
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
        
        # Should have 9 panels
        assert len(panels) >= 9, \
            f"Dashboard should have at least 9 panels, found {len(panels)}"
        
        # Verify panel types
        panel_types = [panel.get('type') for panel in panels]
        assert 'lens' in panel_types, "Dashboard missing Lens visualizations"
    
    def test_required_fields(self, kibana_url, kibana_headers):
        """Test: Dashboard queries contain expected fields"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        panels_json = attributes.get('panelsJSON', '[]')
        
        # Check for system metric fields
        expected_fields = [
            'system.cpu.percent',
            'system.memory.percent',
            'duration_ms',
            'http_status',
            'level',
            'service'
        ]
        
        for field in expected_fields:
            assert field in panels_json, \
                f"Dashboard missing required field: {field}"
    
    def test_percentile_calculations(self, kibana_url, kibana_headers):
        """Test: Dashboard includes P50/P95/P99 percentile calculations"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        panels_json = attributes.get('panelsJSON', '')
        
        # Check for percentile operations
        assert '"percentile":50' in panels_json, "P50 calculation missing"
        assert '"percentile":95' in panels_json, "P95 calculation missing"
        assert '"percentile":99' in panels_json, "P99 calculation missing"
    
    def test_error_filtering(self, kibana_url, kibana_headers):
        """Test: Dashboard includes error filtering"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        panels_json = attributes.get('panelsJSON', '')
        
        # Check for error level queries
        assert 'level: ERROR' in panels_json or 'ERROR' in panels_json, \
            "Error filtering missing"
        assert 'http_status >= 400' in panels_json or '400' in panels_json, \
            "HTTP error status filtering missing"
    
    def test_time_intervals(self, kibana_url, kibana_headers):
        """Test: Dashboard uses appropriate time intervals"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        panels_json = attributes.get('panelsJSON', '')
        
        # Check for date histogram intervals
        assert '"interval":"1m"' in panels_json, "1-minute interval missing"
        assert '"interval":"5m"' in panels_json, "5-minute interval missing"
    
    def test_index_pattern_exists(self, kibana_url, kibana_headers):
        """Test: Required index patterns exist"""
        # Check kis-system-metrics-pattern
        index_pattern_id = "kis-system-metrics-pattern"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/index-pattern/{index_pattern_id}",
            headers=kibana_headers
        )
        
        # Note: Index pattern might not exist until data is indexed
        if response.status_code == 200:
            data = response.json()
            attributes = data.get('attributes', {})
            assert 'title' in attributes, "Index pattern missing title"
        else:
            pytest.skip("Index pattern not created yet (needs Metricbeat data)")
    
    def test_sample_system_metrics(self, kibana_url, kibana_headers):
        """Test: Dashboard can query system metrics if available"""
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
        
        # Create sample system metrics document
        sample_doc = {
            "@timestamp": "2024-02-06T11:00:00Z",
            "system": {
                "cpu": {"percent": 0.45},
                "memory": {"percent": 0.62},
                "disk": {"used": {"percent": 0.38}},
                "network": {
                    "in": {"bytes": 1024000},
                    "out": {"bytes": 512000}
                }
            },
            "duration_ms": 125,
            "http_status": 200,
            "service": "backend",
            "level": "INFO",
            "logger": "api.trading"
        }
        
        index_name = "kis-system-metrics-000001"
        
        # Index sample document
        index_response = requests.post(
            f"{es_url}/{index_name}/_doc",
            json=sample_doc,
            headers={"Content-Type": "application/json"}
        )
        
        if index_response.status_code in [200, 201]:
            # Refresh index
            requests.post(f"{es_url}/{index_name}/_refresh")
            
            # Wait for processing
            time.sleep(2)
            
            # Verify data is queryable
            search_response = requests.post(
                f"{es_url}/{index_name}/_search",
                json={"query": {"match_all": {}}},
                headers={"Content-Type": "application/json"}
            )
            
            assert search_response.status_code == 200, "Sample metrics not indexed"
            search_data = search_response.json()
            assert search_data['hits']['total']['value'] > 0, \
                "Sample metrics not found in index"
    
    def test_dashboard_export(self, kibana_url, kibana_headers):
        """Test: Dashboard can be exported"""
        dashboard_id = "kis-system-health"
        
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
    
    def test_visualization_types(self, kibana_url, kibana_headers):
        """Test: Dashboard includes diverse visualization types"""
        dashboard_id = "kis-system-health"
        response = requests.get(
            f"{kibana_url}/api/saved_objects/dashboard/{dashboard_id}",
            headers=kibana_headers
        )
        
        data = response.json()
        attributes = data.get('attributes', {})
        panels_json = attributes.get('panelsJSON', '')
        
        # Check for different visualization types
        assert 'lnsXY' in panels_json, "Line/Area charts missing"
        assert 'lnsPie' in panels_json, "Pie/Donut charts missing"
        assert 'lnsMetric' in panels_json, "Metric visualizations missing"
        assert 'lnsDatatable' in panels_json, "Data tables missing"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
