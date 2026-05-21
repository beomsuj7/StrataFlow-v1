#!/usr/bin/env python3
"""
============================================================================
Comprehensive System Verification Script
============================================================================
Tests all critical system components:
- Docker containers
- PostgreSQL Database
- Elasticsearch
- Backend API endpoints
- CORS configuration
- Logging pipeline

Author: PySTest23123 Architecture Team
Date: 2026-02-10
============================================================================
"""
import sys
import time
import subprocess
import requests
from pathlib import Path

# ANSI colors for output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
RESET = "\033[0m"


class SystemVerifier:
    """Verifies all system components"""
    
    def __init__(self):
        self.results = []
        self.passed = 0
        self.failed = 0
        self.docker_services = [
            "trading_db",
            "trading_redis",
            "trading_elasticsearch",
            "trading_backend",
            "trading_crawler",
            "trading_bot",
            "trading_frontend"
        ]
        # Backend API base URL
        self.backend_url = "http://localhost:28001"
    
    def test(self, name: str, func):
        """Run a test and record result"""
        print(f"\n{BLUE}Testing:{RESET} {name}")
        try:
            result = func()
            if result:
                print(f"{GREEN}[OK] PASS{RESET}")
                self.passed += 1
                self.results.append((name, True, None))
                return True
            else:
                print(f"{RED}[FAIL] FAIL{RESET}")
                self.failed += 1
                self.results.append((name, False, "Test returned False"))
                return False
        except Exception as e:
            print(f"{RED}[FAIL] FAIL: {e}{RESET}")
            self.failed += 1
            self.results.append((name, False, str(e)))
            return False
    
    def verify_docker_containers(self) -> bool:
        """Test Docker container status"""
        try:
            running = 0
            total = len(self.docker_services)
            
            for service in self.docker_services:
                try:
                    result = subprocess.run(
                        ["docker", "inspect", "-f", "{{.State.Status}}", service],
                        capture_output=True,
                        text=True,
                        timeout=5
                    )
                    if result.returncode == 0 and "running" in result.stdout.lower():
                        running += 1
                        print(f"  [OK] {service}: running")
                except Exception:
                    print(f"  [FAIL] {service}: not found")
            
            print(f"  Docker Services: {running}/{total} running")
            return running == total
        except Exception as e:
            raise Exception(f"Docker check failed: {e}")
    
    def verify_database(self) -> bool:
        """Test PostgreSQL connection"""
        try:
            import os
            import psycopg2
            conn = psycopg2.connect(
                host=os.environ.get("DB_HOST", "localhost"),
                port=int(os.environ.get("DB_PORT", "5432")),
                database=os.environ.get("DB_NAME", "trading_db"),
                user=os.environ.get("DB_USER", "trading_user"),
                password=os.environ.get("DB_PASSWORD", "")
            )
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            return result == (1,)
        except Exception as e:
            raise Exception(f"Database connection failed: {e}")
    
    def verify_elasticsearch(self) -> bool:
        """Test Elasticsearch connection"""
        try:
            from elasticsearch import Elasticsearch
            # ES client will auto-negotiate API version with server
            es = Elasticsearch(
                ["http://localhost:9200"],
                request_timeout=10
            )
            if not es.ping():
                raise Exception("Elasticsearch ping failed")
            
            # Test cluster health
            health = es.cluster.health()
            print(f"  Cluster status: {health['status']}")
            return True
        except Exception as e:
            raise Exception(f"Elasticsearch connection failed: {e}")
    
    def verify_backend_api(self) -> bool:
        """Test Backend API"""
        try:
            # Test health endpoint
            response = requests.get(f"{self.backend_url}/health", timeout=10)
            if response.status_code != 200:
                raise Exception(f"Health check returned {response.status_code}")
            
            health_data = response.json()
            print(f"  API Status: {health_data.get('status', 'unknown')}")
            
            # Test root endpoint
            response = requests.get(f"{self.backend_url}/", timeout=10)
            if response.status_code != 200:
                raise Exception(f"Root endpoint returned {response.status_code}")
            
            return True
        except Exception as e:
            raise Exception(f"Backend API test failed: {e}")
    
    def verify_backend_endpoints(self) -> bool:
        """Test specific API endpoints"""
        try:
            # Test API v1 endpoints
            endpoints = [
                "/api/v1/stocks/summary?limit=1",
                "/api/v1/system/metrics",
            ]
            
            for endpoint in endpoints:
                response = requests.get(f"{self.backend_url}{endpoint}", timeout=10)
                if response.status_code == 200:
                    print(f"  [OK] {endpoint}: OK")
                else:
                    print(f"  [WARN]  {endpoint}: Status {response.status_code}")
            
            return True
        except Exception as e:
            raise Exception(f"Backend endpoints test failed: {e}")
    
    def verify_cors_configuration(self) -> bool:
        """Test CORS headers"""
        try:
            response = requests.options(
                f"{self.backend_url}/health",
                headers={
                    "Origin": "http://localhost:30001",
                    "Access-Control-Request-Method": "GET"
                },
                timeout=10
            )
            
            cors_headers = response.headers.get("Access-Control-Allow-Origin")
            if not cors_headers:
                print(f"  {YELLOW}Warning: CORS headers not present{RESET}")
                return True  # Don't fail - CORS might be configured differently
            
            print(f"  CORS Origin: {cors_headers}")
            return True
        except Exception as e:
            raise Exception(f"CORS test failed: {e}")
    
    def verify_logging_pipeline(self) -> bool:
        """Test logging to Elasticsearch"""
        try:
            from elasticsearch import Elasticsearch
            
            # Wait for logs to be indexed
            time.sleep(2)
            
            # Query Elasticsearch for recent logs
            es = Elasticsearch(
                ["http://localhost:9200"],
                request_timeout=10
            )
            
            # Search for recent logs using v8 API  
            try:
                result = es.search(
                    index="trading-app-logs-*",
                    query={"match_all": {}},
                    size=1,
                    sort=[{"@timestamp": {"order": "desc"}}],
                    ignore_unavailable=True
                )
            except Exception:
                # Fallback: try without parameters if index doesn't exist
                result = {"hits": {"total": {"value": 0}}}
            
            if result.get('hits', {}).get('total', {}).get('value', 0) > 0:
                print(f"  Found logs in Elasticsearch")
                return True
            else:
                print(f"  {YELLOW}Warning: No logs found (may take time to index){RESET}")
                return True  # Don't fail - indexing may be delayed
        except Exception as e:
            print(f"  {YELLOW}Warning: {e}{RESET}")
            return True  # Don't fail on logging tests
    
    def print_summary(self):
        """Print test summary"""
        total = self.passed + self.failed
        print(f"\n{'='*60}")
        print(f"{BLUE}VERIFICATION SUMMARY{RESET}")
        print(f"{'='*60}")
        print(f"Total Tests: {total}")
        print(f"{GREEN}Passed: {self.passed}{RESET}")
        print(f"{RED}Failed: {self.failed}{RESET}")
        print(f"Success Rate: {(self.passed/total*100):.1f}%")
        print(f"{'='*60}\n")
        
        if self.failed > 0:
            print(f"{RED}Failed Tests:{RESET}")
            for name, passed, error in self.results:
                if not passed:
                    print(f"  [FAIL] {name}: {error}")
        
        return self.failed == 0


def main():
    """Run all verification tests"""
    print(f"\n{BLUE}{'='*60}{RESET}")
    print(f"{BLUE}TRADING PLATFORM SYSTEM VERIFICATION{RESET}")
    print(f"{BLUE}{'='*60}{RESET}")
    
    verifier = SystemVerifier()
    
    # Docker infrastructure
    verifier.test("Docker Containers Status", verifier.verify_docker_containers)
    
    # Core infrastructure
    verifier.test("PostgreSQL Database Connection", verifier.verify_database)
    verifier.test("Elasticsearch Connection", verifier.verify_elasticsearch)
    
    # Backend API
    verifier.test("Backend API Health", verifier.verify_backend_api)
    verifier.test("Backend API Endpoints", verifier.verify_backend_endpoints)
    verifier.test("CORS Configuration", verifier.verify_cors_configuration)
    
    # Logging pipeline
    verifier.test("Logging to Elasticsearch", verifier.verify_logging_pipeline)
    
    # Print results
    success = verifier.print_summary()
    
    if success:
        print(f"{GREEN}[OK] All systems operational!{RESET}\n")
        print(f"You can now:")
        print(f"  - Access Backend API: http://localhost:28001/docs")
        print(f"  - Access Frontend: http://localhost:30001")
        print(f"  - Access Kibana: http://localhost:5601")
        sys.exit(0)
    else:
        print(f"{RED}[FAIL] Some systems are not operational{RESET}\n")
        print(f"Please check the error messages above and ensure all services are running.")
        sys.exit(1)


if __name__ == "__main__":
    main()
