#!/usr/bin/env python3
"""
============================================================================
Infrastructure Checker - Python Venv Based
============================================================================
Purpose: Check all infrastructure requirements before running full-stack
Author: PySTest23123 Architecture Team
Date: 2026-02-10
============================================================================
"""

import subprocess
import sys
from pathlib import Path
from typing import Tuple


class Colors:
    """ANSI color codes"""
    BLUE = "\033[94m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


class InfraChecker:
    """Infrastructure prerequisite checker"""
    
    def __init__(self):
        self.checks_passed = 0
        self.checks_failed = 0
        self.project_root = Path(__file__).parent.parent
    
    def check(self, name: str, func) -> bool:
        """Run a check and record result"""
        print(f"\n{Colors.BLUE}Checking:{Colors.RESET} {name}")
        try:
            passed, message = func()
            if passed:
                print(f"{Colors.GREEN}[OK] PASS{Colors.RESET}: {message}")
                self.checks_passed += 1
                return True
            else:
                print(f"{Colors.RED}[FAIL] FAIL{Colors.RESET}: {message}")
                self.checks_failed += 1
                return False
        except Exception as e:
            print(f"{Colors.RED}[FAIL] ERROR{Colors.RESET}: {e}")
            self.checks_failed += 1
            return False
    
    def check_python_venv(self) -> Tuple[bool, str]:
        """Verify Python virtual environment is active"""
        venv_path = self.project_root / ".venv"
        
        if not venv_path.exists():
            return False, f"Virtual environment not found at {venv_path}"
        
        # Check if current Python is from venv
        current_python = Path(sys.executable)
        if ".venv" in str(current_python):
            return True, f"Active (Python {sys.version.split()[0]})"
        else:
            return False, f"Not active. Run: .venv\\Scripts\\activate (Windows) or source .venv/bin/activate (Linux)"
    
    def check_docker_daemon(self) -> Tuple[bool, str]:
        """Check if Docker daemon is running"""
        try:
            result = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return True, "Docker daemon is running"
            else:
                return False, "Docker daemon is not responding"
        except subprocess.TimeoutExpired:
            return False, "Docker command timed out"
        except FileNotFoundError:
            return False, "Docker is not installed or not in PATH"
        except Exception as e:
            return False, f"Docker check failed: {e}"
    
    def check_docker_compose(self) -> Tuple[bool, str]:
        """Check if docker-compose is available"""
        try:
            result = subprocess.run(
                ["docker-compose", "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                version = result.stdout.strip()
                return True, f"Available ({version})"
            else:
                return False, "docker-compose not responding"
        except FileNotFoundError:
            return False, "docker-compose is not installed"
        except Exception as e:
            return False, f"Check failed: {e}"
    
    def check_docker_services(self) -> Tuple[bool, str]:
        """Check if Docker services are running"""
        services = [
            "trading_db",
            "trading_redis",
            "trading_elasticsearch",
            "trading_backend",
            "trading_crawler",
            "trading_bot",
            "trading_frontend"
        ]
        
        running = []
        stopped = []
        
        for service in services:
            try:
                result = subprocess.run(
                    ["docker", "inspect", "-f", "{{.State.Status}}", service],
                    capture_output=True,
                    text=True,
                    timeout=3
                )
                if result.returncode == 0 and "running" in result.stdout.lower():
                    running.append(service)
                else:
                    stopped.append(service)
            except Exception:
                stopped.append(service)
        
        total = len(services)
        if len(running) == total:
            return True, f"All {total} services running"
        elif len(running) > 0:
            return False, f"{len(running)}/{total} services running. Stopped: {', '.join(stopped)}"
        else:
            return False, "No services running. Start with: docker-compose up -d"
    
    def check_required_packages(self) -> Tuple[bool, str]:
        """Check if required Python packages are installed"""
        required_packages = [
            "fastapi",
            "sqlalchemy",
            "psycopg2",
            "redis",
            "elasticsearch",
            "httpx",
            "websockets",
            "pytest"
        ]
        
        missing = []
        for package in required_packages:
            try:
                __import__(package)
            except ImportError:
                missing.append(package)
        
        if not missing:
            return True, f"All {len(required_packages)} required packages installed"
        else:
            return False, f"Missing packages: {', '.join(missing)}. Run: pip install -r requirements.txt"
    
    def check_env_file(self) -> Tuple[bool, str]:
        """Check if .env file exists"""
        env_file = self.project_root / ".env"
        env_example = self.project_root / ".env.example"
        
        if env_file.exists():
            return True, ".env file exists"
        elif env_example.exists():
            return False, ".env file missing. Copy from .env.example"
        else:
            return False, ".env and .env.example missing"
    
    def print_summary(self):
        """Print check summary"""
        total = self.checks_passed + self.checks_failed
        print(f"\n{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"{Colors.BLUE}{Colors.BOLD}Infrastructure Check Summary{Colors.RESET}")
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"Total Checks: {total}")
        print(f"{Colors.GREEN}Passed: {self.checks_passed}{Colors.RESET}")
        print(f"{Colors.RED}Failed: {self.checks_failed}{Colors.RESET}")
        
        if self.checks_failed == 0:
            print(f"\n{Colors.GREEN}{Colors.BOLD}[OK] All infrastructure checks passed!{Colors.RESET}")
            print(f"\n{Colors.BLUE}Ready to run:{Colors.RESET}")
            print(f"  python scripts/run_fullstack_verification.py")
        else:
            print(f"\n{Colors.YELLOW}{Colors.BOLD}[WARNING] Please fix the failed checks before proceeding{Colors.RESET}")
        
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}\n")
    
    def run(self) -> int:
        """Run all infrastructure checks"""
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"{Colors.BLUE}{Colors.BOLD}PySTest23123 - Infrastructure Prerequisites{Colors.RESET}")
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
        
        # Run all checks
        self.check("Python Virtual Environment", self.check_python_venv)
        self.check("Required Python Packages", self.check_required_packages)
        self.check("Environment Configuration", self.check_env_file)
        self.check("Docker Daemon", self.check_docker_daemon)
        self.check("Docker Compose", self.check_docker_compose)
        self.check("Docker Services", self.check_docker_services)
        
        # Print summary
        self.print_summary()
        
        return 0 if self.checks_failed == 0 else 1


def main():
    """Entry point"""
    checker = InfraChecker()
    exit_code = checker.run()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
