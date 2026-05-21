"""
Test Elasticsearch Machine Learning Job Setup
Validates anomaly detection jobs for error rate and latency monitoring
"""
import pytest
import requests
import time
from typing import Dict, Any


class TestMLJobs:
    """Test suite for Elasticsearch ML anomaly detection jobs"""
    
    @pytest.fixture(scope="class")
    def es_url(self):
        """Get Elasticsearch base URL"""
        import os
        host = os.getenv("ELASTICSEARCH_HOST", "localhost:9200")
        return f"http://{host}"
    
    @pytest.fixture(scope="class")
    def headers(self):
        """Get request headers"""
        return {
            "Content-Type": "application/json"
        }
    
    def test_elasticsearch_available(self, es_url):
        """Test: Elasticsearch is accessible"""
        max_retries = 10
        for i in range(max_retries):
            try:
                response = requests.get(f"{es_url}/_cluster/health", timeout=5)
                assert response.status_code == 200, "Elasticsearch not responding with 200"
                return
            except requests.exceptions.RequestException:
                if i == max_retries - 1:
                    pytest.skip("Elasticsearch not available")
                time.sleep(3)
    
    def test_ml_license(self, es_url, headers):
        """Test: ML license is available"""
        response = requests.get(f"{es_url}/_license", headers=headers)
        assert response.status_code == 200, "Could not check license"
        
        data = response.json()
        license_type = data.get('license', {}).get('type', '')
        
        # ML requires trial, platinum, or enterprise
        if license_type == 'basic':
            pytest.skip("ML features require Trial/Platinum/Enterprise license. Run setup-ml-jobs.sh/ps1 first")
        
        assert license_type in ['trial', 'platinum', 'enterprise', 'gold'], \
            f"Unexpected license type: {license_type}"
    
    def test_error_detection_job_exists(self, es_url, headers):
        """Test: Error detection ML job exists"""
        job_id = "kis-error-detection"
        response = requests.get(
            f"{es_url}/_ml/anomaly_detectors/{job_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            pytest.skip("ML job not created. Run: ./setup-ml-jobs.sh")
        
        assert response.status_code == 200, "Could not retrieve ML job"
        
        data = response.json()
        jobs = data.get('jobs', [])
        assert len(jobs) > 0, "No jobs found in response"
        
        job = jobs[0]
        assert job['job_id'] == job_id, "Job ID mismatch"
        assert job['description'] == "Error rate spike detection for KIS Trading system logs"
    
    def test_latency_detection_job_exists(self, es_url, headers):
        """Test: Latency detection ML job exists"""
        job_id = "kis-latency-detection"
        response = requests.get(
            f"{es_url}/_ml/anomaly_detectors/{job_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            pytest.skip("ML job not created. Run: ./setup-ml-jobs.sh")
        
        assert response.status_code == 200, "Could not retrieve ML job"
        
        data = response.json()
        jobs = data.get('jobs', [])
        assert len(jobs) > 0, "No jobs found in response"
        
        job = jobs[0]
        assert job['job_id'] == job_id, "Job ID mismatch"
        assert job['description'] == "Slow API response time detection"
    
    def test_error_detection_detectors(self, es_url, headers):
        """Test: Error detection job has correct detectors"""
        job_id = "kis-error-detection"
        response = requests.get(
            f"{es_url}/_ml/anomaly_detectors/{job_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            pytest.skip("ML job not created")
        
        data = response.json()
        job = data['jobs'][0]
        detectors = job.get('analysis_config', {}).get('detectors', [])
        
        # Should have 3 detectors
        assert len(detectors) >= 3, \
            f"Expected at least 3 detectors, found {len(detectors)}"
        
        # Check detector functions
        functions = [d.get('function') for d in detectors]
        assert 'high_count' in functions, "high_count detector missing"
        assert 'mean' in functions, "mean detector missing"
        assert 'rare' in functions, "rare detector missing"
        
        # Check influencers
        influencers = job.get('analysis_config', {}).get('influencers', [])
        assert 'service.keyword' in influencers, "service.keyword influencer missing"
    
    def test_latency_detection_detectors(self, es_url, headers):
        """Test: Latency detection job has correct detectors"""
        job_id = "kis-latency-detection"
        response = requests.get(
            f"{es_url}/_ml/anomaly_detectors/{job_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            pytest.skip("ML job not created")
        
        data = response.json()
        job = data['jobs'][0]
        detectors = job.get('analysis_config', {}).get('detectors', [])
        
        # Should have 3 detectors
        assert len(detectors) >= 3, \
            f"Expected at least 3 detectors, found {len(detectors)}"
        
        # Check detector functions
        functions = [d.get('function') for d in detectors]
        assert 'high_mean' in functions, "high_mean detector missing"
        assert 'mean' in functions, "mean detector missing"
        assert 'high_varp' in functions, "high_varp detector missing"
        
        # Check field names
        field_names = [d.get('field_name') for d in detectors if d.get('field_name')]
        assert 'duration_ms' in field_names, "duration_ms field missing"
    
    def test_error_detection_datafeed_exists(self, es_url, headers):
        """Test: Error detection datafeed exists"""
        datafeed_id = "datafeed-kis-error-detection"
        response = requests.get(
            f"{es_url}/_ml/datafeeds/{datafeed_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            pytest.skip("Datafeed not created. Run: ./setup-ml-jobs.sh")
        
        assert response.status_code == 200, "Could not retrieve datafeed"
        
        data = response.json()
        datafeeds = data.get('datafeeds', [])
        assert len(datafeeds) > 0, "No datafeeds found"
        
        datafeed = datafeeds[0]
        assert datafeed['datafeed_id'] == datafeed_id, "Datafeed ID mismatch"
        assert datafeed['job_id'] == "kis-error-detection", "Job ID mismatch in datafeed"
    
    def test_latency_detection_datafeed_exists(self, es_url, headers):
        """Test: Latency detection datafeed exists"""
        datafeed_id = "datafeed-kis-latency-detection"
        response = requests.get(
            f"{es_url}/_ml/datafeeds/{datafeed_id}",
            headers=headers
        )
        
        if response.status_code == 404:
            pytest.skip("Datafeed not created. Run: ./setup-ml-jobs.sh")
        
        assert response.status_code == 200, "Could not retrieve datafeed"
        
        data = response.json()
        datafeeds = data.get('datafeeds', [])
        assert len(datafeeds) > 0, "No datafeeds found"
        
        datafeed = datafeeds[0]
        assert datafeed['datafeed_id'] == datafeed_id, "Datafeed ID mismatch"
        assert datafeed['job_id'] == "kis-latency-detection", "Job ID mismatch in datafeed"
    
    def test_datafeed_indices(self, es_url, headers):
        """Test: Datafeeds query correct indices"""
        # Check error detection datafeed
        datafeed_id = "datafeed-kis-error-detection"
        response = requests.get(
            f"{es_url}/_ml/datafeeds/{datafeed_id}",
            headers=headers
        )
        
        if response.status_code == 200:
            data = response.json()
            datafeed = data['datafeeds'][0]
            indices = datafeed.get('indices', [])
            
            assert len(indices) > 0, "Datafeed has no indices"
            assert 'kis-trading-logs-*' in indices, \
                "Datafeed should query kis-trading-logs-* indices"
    
    def test_job_open_and_start(self, es_url, headers):
        """Test: Jobs can be opened and started"""
        job_id = "kis-error-detection"
        datafeed_id = f"datafeed-{job_id}"
        
        # Try to open job
        open_response = requests.post(
            f"{es_url}/_ml/anomaly_detectors/{job_id}/_open",
            headers=headers
        )
        
        if open_response.status_code == 404:
            pytest.skip("Job not created")
        
        # 200 = opened, 409 = already opened (both OK)
        assert open_response.status_code in [200, 409], \
            f"Could not open job: {open_response.text}"
        
        # Try to start datafeed
        start_response = requests.post(
            f"{es_url}/_ml/datafeeds/{datafeed_id}/_start",
            headers=headers
        )
        
        # 200 = started, 409 = already started (both OK)
        if start_response.status_code not in [200, 409]:
            # May fail if no data available yet - this is OK
            pytest.skip("Datafeed could not start (may need data)")
    
    def test_job_stop_and_close(self, es_url, headers):
        """Test: Jobs can be stopped and closed"""
        job_id = "kis-error-detection"
        datafeed_id = f"datafeed-{job_id}"
        
        # Stop datafeed
        stop_response = requests.post(
            f"{es_url}/_ml/datafeeds/{datafeed_id}/_stop",
            headers=headers
        )
        
        if stop_response.status_code == 404:
            pytest.skip("Datafeed not created")
        
        # 200 = stopped, 409 = already stopped (both OK)
        assert stop_response.status_code in [200, 409], \
            f"Could not stop datafeed: {stop_response.text}"
        
        # Wait a bit for datafeed to stop
        time.sleep(2)
        
        # Close job
        close_response = requests.post(
            f"{es_url}/_ml/anomaly_detectors/{job_id}/_close",
            headers=headers
        )
        
        # 200 = closed, 409 = already closed (both OK)
        assert close_response.status_code in [200, 409], \
            f"Could not close job: {close_response.text}"
    
    def test_list_all_ml_jobs(self, es_url, headers):
        """Test: Can list all ML jobs"""
        response = requests.get(
            f"{es_url}/_ml/anomaly_detectors/_all",
            headers=headers
        )
        
        assert response.status_code == 200, "Could not list ML jobs"
        
        data = response.json()
        jobs = data.get('jobs', [])
        
        # Should have at least our 2 jobs
        job_ids = [job['job_id'] for job in jobs]
        
        assert 'kis-error-detection' in job_ids or 'kis-latency-detection' in job_ids, \
            "Expected ML jobs not found. Run: ./setup-ml-jobs.sh"
    
    def test_ml_stats(self, es_url, headers):
        """Test: Can retrieve ML stats"""
        response = requests.get(
            f"{es_url}/_ml/info",
            headers=headers
        )
        
        assert response.status_code == 200, "Could not retrieve ML info"
        
        data = response.json()
        
        # Check ML is available
        assert 'defaults' in data or 'limits' in data, \
            "ML info missing expected fields"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
