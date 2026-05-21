#!/usr/bin/env python3
"""
============================================================================
Master Full-Stack Verification Script
============================================================================
Purpose: Orchestrate all verification tests for PySTest23123
- Docker infrastructure checks
- Backend system verification
- Frontend-Backend E2E screen tests
- Comprehensive reporting

Author: PySTest23123 Architecture Team
Date: 2026-02-10
============================================================================
"""

import asyncio
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path


# ANSI colors
class Colors:
    BLUE = "\033[94m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


class FullStackVerifier:
    """Master verification orchestrator"""
    
    def __init__(self):
        self.start_time = datetime.now()
        self.results = {
            "docker": None,
            "backend": None,
            "e2e": None
        }
        self.project_root = Path(__file__).parent.parent
    
    def print_header(self, title: str):
        """Print section header"""
        print(f"\n{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"{Colors.BLUE}{Colors.BOLD}{title}{Colors.RESET}")
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
    
    def print_section(self, section: str, status: str):
        """Print section result"""
        color = Colors.GREEN if status == "PASS" else Colors.RED
        icon = "[OK]" if status == "PASS" else "[FAIL]"
        print(f"{color}{icon} {section}: {status}{Colors.RESET}")
    
    def run_command(self, cmd: list, cwd: Path = None) -> int:
        """Run subprocess command"""
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd or self.project_root,
                capture_output=False,
                text=True
            )
            return result.returncode
        except Exception as e:
            print(f"{Colors.RED}Error running command: {e}{Colors.RESET}")
            return 1
    
    def verify_docker(self) -> bool:
        """Step 1: Verify Docker infrastructure"""
        self.print_header("📦 STEP 1/3: Docker Infrastructure Check")
        
        services = [
            "trading_db",
            "trading_redis", 
            "trading_elasticsearch",
            "trading_backend",
            "trading_crawler",
            "trading_bot",
            "trading_frontend"
        ]
        
        running = 0
        for service in services:
            try:
                result = subprocess.run(
                    ["docker", "inspect", "-f", "{{.State.Status}}", service],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                if result.returncode == 0 and "running" in result.stdout.lower():
                    print(f"  {Colors.GREEN}[OK]{Colors.RESET} {service}: running")
                    running += 1
                else:
                    print(f"  {Colors.RED}[FAIL]{Colors.RESET} {service}: not running")
            except Exception as e:
                print(f"  {Colors.RED}[FAIL]{Colors.RESET} {service}: error ({e})")
        
        total = len(services)
        percentage = (running / total * 100) if total > 0 else 0
        
        print(f"\n  Docker Services: {running}/{total} running ({percentage:.1f}%)")
        
        self.results["docker"] = {
            "total": total,
            "running": running,
            "percentage": percentage,
            "passed": running == total
        }
        
        return running == total
    
    def verify_backend(self) -> bool:
        """Step 2: Verify backend system"""
        self.print_header("🔧 STEP 2/3: Backend System Verification")
        
        verify_script = self.project_root / "scripts" / "verify_system.py"
        
        if not verify_script.exists():
            print(f"{Colors.RED}Error: verify_system.py not found{Colors.RESET}")
            return False
        
        # Run backend verification
        exit_code = self.run_command([sys.executable, str(verify_script)])
        
        passed = exit_code == 0
        self.results["backend"] = {
            "exit_code": exit_code,
            "passed": passed
        }
        
        return passed
    
    def verify_e2e(self) -> bool:
        """Step 3: E2E screen tests"""
        self.print_header("🎨 STEP 3/3: Frontend-Backend E2E Screen Tests")
        
        e2e_script = self.project_root / "infra" / "scripts" / "e2e_screen_test.py"
        
        if not e2e_script.exists():
            print(f"{Colors.RED}Error: e2e_screen_test.py not found{Colors.RESET}")
            return False
        
        # Run E2E tests
        exit_code = self.run_command([sys.executable, str(e2e_script)])
        
        # Read E2E report if available
        report_file = self.project_root / "e2e_screen_test_report.json"
        report_data = None
        
        if report_file.exists():
            try:
                with open(report_file, "r") as f:
                    report_data = json.load(f)
            except Exception:
                pass
        
        passed = exit_code == 0
        self.results["e2e"] = {
            "exit_code": exit_code,
            "passed": passed,
            "report": report_data
        }
        
        return passed
    
    def generate_final_report(self):
        """Generate final comprehensive report"""
        self.print_header("📊 FINAL REPORT")
        
        end_time = datetime.now()
        duration = (end_time - self.start_time).total_seconds()
        
        # Summary
        sections = {
            "Docker Infrastructure": self.results["docker"]["passed"] if self.results["docker"] else False,
            "Backend System": self.results["backend"]["passed"] if self.results["backend"] else False,
            "E2E Screen Tests": self.results["e2e"]["passed"] if self.results["e2e"] else False
        }
        
        print()
        for section, passed in sections.items():
            self.print_section(section, "PASS" if passed else "FAIL")
        
        all_passed = all(sections.values())
        
        print(f"\n{Colors.BLUE}{'='*70}{Colors.RESET}")
        if all_passed:
            print(f"{Colors.GREEN}{Colors.BOLD}🎉 ALL VERIFICATIONS PASSED!{Colors.RESET}")
        else:
            print(f"{Colors.YELLOW}{Colors.BOLD}[WARN]  SOME VERIFICATIONS FAILED{Colors.RESET}")
        
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"\n⏱️  Duration: {duration:.2f}s")
        print(f"📅 Completed: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Save comprehensive report
        report_data = {
            "timestamp": end_time.isoformat(),
            "duration_seconds": duration,
            "results": self.results,
            "overall_passed": all_passed
        }
        
        report_file = self.project_root / "fullstack_verification_report.json"
        with open(report_file, "w") as f:
            json.dump(report_data, f, indent=2)
        
        print(f"💾 Full report saved: {report_file}")
        
        # Print next steps
        if all_passed:
            print(f"\n{Colors.GREEN}🚀 System is ready for production!{Colors.RESET}")
            print("\nAccess URLs:")
            print("  • Frontend:  http://localhost:30001")
            print("  • Backend:   http://localhost:28001/docs")
            print("  • Kibana:    http://localhost:5601")
        else:
            print(f"\n{Colors.YELLOW}[WARN]  Please fix failed components before deployment{Colors.RESET}")
            
            if not self.results["docker"]["passed"]:
                print("\n📌 Docker Fix: Ensure all containers are running:")
                print("   docker-compose up -d")
            
            if not self.results["backend"]["passed"]:
                print("\n📌 Backend Fix: Check backend logs and configuration")
            
            if not self.results["e2e"]["passed"]:
                print("\n📌 E2E Fix: Verify frontend-backend connectivity")
        
        print()
        return all_passed
    
    def run(self) -> int:
        """Run all verification steps"""
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"{Colors.BLUE}{Colors.BOLD}🚀 PySTest23123 - Full-Stack Verification{Colors.RESET}")
        print(f"{Colors.BLUE}{'='*70}{Colors.RESET}")
        print(f"⏰ Started: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        try:
            # Run all verification steps
            docker_ok = self.verify_docker()
            
            # Only continue if Docker is OK
            if docker_ok:
                self.verify_backend()
                self.verify_e2e()
            else:
                print(f"\n{Colors.YELLOW}[WARN]  Skipping backend/E2E tests - Docker not ready{Colors.RESET}")
                self.results["backend"] = {"passed": False, "exit_code": -1}
                self.results["e2e"] = {"passed": False, "exit_code": -1}
            
            # Generate final report
            all_passed = self.generate_final_report()
            
            return 0 if all_passed else 1
            
        except KeyboardInterrupt:
            print(f"\n{Colors.YELLOW}[WARN]  Verification interrupted by user{Colors.RESET}")
            return 130
        except Exception as e:
            print(f"\n{Colors.RED}[FAIL] Fatal error: {e}{Colors.RESET}")
            return 1


def main():
    """Entry point"""
    verifier = FullStackVerifier()
    exit_code = verifier.run()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
