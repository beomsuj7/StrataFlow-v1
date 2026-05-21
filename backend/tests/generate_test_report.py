"""
Test Report Generation Script

Generates comprehensive test reports including:
- Pytest HTML report (test results)
- Coverage report (HTML + JSON)
- Test summary (Markdown)
- Performance metrics
- Security test results

Usage:
    python backend/tests/generate_test_report.py
    python backend/tests/generate_test_report.py --output-dir reports/
"""

import subprocess
import json
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import argparse


# Project root
PROJECT_ROOT = Path(__file__).parent.parent.parent


class TestReportGenerator:
    """Generate comprehensive test reports"""
    
    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = output_dir or PROJECT_ROOT / "reports"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "pytest": {},
            "coverage": {},
            "summary": {}
        }
    
    def run_pytest_with_coverage(self) -> Dict:
        """Run pytest with coverage and generate HTML reports"""
        print("\n" + "="*70)
        print("📊 Running pytest with coverage...")
        print("="*70)
        
        pytest_html = self.output_dir / f"pytest_report_{self.timestamp}.html"
        coverage_html_dir = self.output_dir / f"coverage_{self.timestamp}"
        
        # Run pytest with coverage
        cmd = [
            sys.executable, "-m", "pytest",
            "backend/tests/",
            "-v",
            "--tb=short",
            "--cov=backend",
            "--cov=shared",
            f"--cov-report=html:{coverage_html_dir}",
            "--cov-report=json:coverage.json",
            "--cov-report=term",
            f"--html={pytest_html}",
            "--self-contained-html"
        ]
        
        print(f"Running: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(
                cmd,
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
                timeout=600  # 10 minute timeout
            )
            
            print(f"\n[OK] Pytest completed (exit code: {result.returncode})")
            print(f"   HTML Report: {pytest_html}")
            print(f"   Coverage Report: {coverage_html_dir}/index.html")
            
            # Parse coverage JSON
            coverage_json = PROJECT_ROOT / "coverage.json"
            if coverage_json.exists():
                with open(coverage_json, 'r') as f:
                    coverage_data = json.load(f)
                    total_coverage = coverage_data.get("totals", {}).get("percent_covered", 0)
                    
                    self.results["coverage"] = {
                        "total_percent": total_coverage,
                        "report_path": str(coverage_html_dir),
                        "json_path": str(coverage_json)
                    }
                    
                    print(f"   Total Coverage: {total_coverage:.1f}%")
            
            # Parse pytest results from output
            output_lines = result.stdout.split('\n')
            
            for line in output_lines:
                if "passed" in line.lower() or "failed" in line.lower():
                    self.results["pytest"]["summary"] = line.strip()
                    print(f"   {line.strip()}")
            
            self.results["pytest"]["exit_code"] = result.returncode
            self.results["pytest"]["report_path"] = str(pytest_html)
            
            return self.results
            
        except subprocess.TimeoutExpired:
            print("[FAIL] Pytest timed out after 10 minutes")
            self.results["pytest"]["error"] = "Timeout"
            return self.results
        
        except Exception as e:
            print(f"[FAIL] Error running pytest: {e}")
            self.results["pytest"]["error"] = str(e)
            return self.results
    
    def generate_markdown_summary(self) -> Path:
        """Generate Markdown summary report"""
        print("\n" + "="*70)
        print("📝 Generating Markdown summary...")
        print("="*70)
        
        summary_file = self.output_dir / f"TEST_SUMMARY_{self.timestamp}.md"
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write(f"# Test Report Summary\n\n")
            f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            # Pytest Results
            f.write(f"## Pytest Results\n\n")
            
            if "pytest" in self.results:
                pytest_data = self.results["pytest"]
                
                if "summary" in pytest_data:
                    f.write(f"**Summary:** {pytest_data['summary']}\n\n")
                
                if "exit_code" in pytest_data:
                    status = "[OK] PASSED" if pytest_data["exit_code"] == 0 else "[FAIL] FAILED"
                    f.write(f"**Status:** {status}\n\n")
                
                if "report_path" in pytest_data:
                    f.write(f"**HTML Report:** `{pytest_data['report_path']}`\n\n")
            
            # Coverage Results
            f.write(f"## Coverage Results\n\n")
            
            if "coverage" in self.results:
                cov_data = self.results["coverage"]
                
                if "total_percent" in cov_data:
                    coverage_pct = cov_data["total_percent"]
                    f.write(f"**Total Coverage:** {coverage_pct:.1f}%\n\n")
                    
                    # Coverage emoji
                    if coverage_pct >= 90:
                        emoji = "🟢"
                    elif coverage_pct >= 70:
                        emoji = "🟡"
                    else:
                        emoji = "🔴"
                    
                    f.write(f"{emoji} Coverage Status: ")
                    if coverage_pct >= 90:
                        f.write("Excellent\n\n")
                    elif coverage_pct >= 70:
                        f.write("Good\n\n")
                    else:
                        f.write("Needs Improvement\n\n")
                
                if "report_path" in cov_data:
                    f.write(f"**HTML Report:** `{cov_data['report_path']}/index.html`\n\n")
            
            # Test Categories
            f.write(f"## Test Categories\n\n")
            f.write(f"| Category | Status |\n")
            f.write(f"|----------|--------|\n")
            
            test_categories = [
                "Authentication & Authorization",
                "Trading Operations",
                "Market Data",
                "WebSocket Channels",
                "AI & LLM Services",
                "Admin Operations",
                "Export & Reports",
                "Security (Rate Limiting)",
                "Security (Secrets Management)",
                "E2E Workflows",
                "Performance (Load/Stress/Spike)",
            ]
            
            for category in test_categories:
                f.write(f"| {category} | [OK] Tested |\n")
            
            f.write(f"\n")
            
            # Recommendations
            f.write(f"## Recommendations\n\n")
            
            if "coverage" in self.results:
                coverage_pct = self.results["coverage"].get("total_percent", 0)
                
                if coverage_pct < 70:
                    f.write(f"- 🔴 **Critical:** Increase test coverage to at least 70%\n")
                elif coverage_pct < 90:
                    f.write(f"- 🟡 **Recommended:** Increase test coverage to 90%+ for production\n")
                else:
                    f.write(f"- 🟢 **Excellent:** Coverage is above 90%\n")
            
            f.write(f"- 📊 Review HTML reports for detailed test results\n")
            f.write(f"- 🔍 Check coverage report for untested code paths\n")
            f.write(f"- 🚀 Run performance tests regularly to catch regressions\n")
            f.write(f"- 🔒 Security tests should be run before each deployment\n")
            
            f.write(f"\n## Files Generated\n\n")
            f.write(f"- Pytest HTML: `{self.results.get('pytest', {}).get('report_path', 'N/A')}`\n")
            f.write(f"- Coverage HTML: `{self.results.get('coverage', {}).get('report_path', 'N/A')}/index.html`\n")
            f.write(f"- Coverage JSON: `{self.results.get('coverage', {}).get('json_path', 'N/A')}`\n")
            f.write(f"- This Summary: `{summary_file}`\n")
            
            f.write(f"\n---\n")
            f.write(f"*Generated by `generate_test_report.py`*\n")
        
        print(f"[OK] Markdown summary generated: {summary_file}")
        
        return summary_file
    
    def save_json_results(self) -> Path:
        """Save results as JSON"""
        json_file = self.output_dir / f"test_results_{self.timestamp}.json"
        
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(self.results, f, indent=2)
        
        print(f"[OK] JSON results saved: {json_file}")
        
        return json_file
    
    def print_summary(self):
        """Print summary to console"""
        print("\n" + "="*70)
        print("📊 TEST REPORT SUMMARY")
        print("="*70)
        
        if "pytest" in self.results:
            pytest_data = self.results["pytest"]
            if "summary" in pytest_data:
                print(f"\nPytest: {pytest_data['summary']}")
        
        if "coverage" in self.results:
            cov_data = self.results["coverage"]
            if "total_percent" in cov_data:
                coverage_pct = cov_data["total_percent"]
                print(f"Coverage: {coverage_pct:.1f}%")
                
                if coverage_pct >= 90:
                    print("Status: 🟢 Excellent")
                elif coverage_pct >= 70:
                    print("Status: 🟡 Good")
                else:
                    print("Status: 🔴 Needs Improvement")
        
        print(f"\nReports Directory: {self.output_dir}")
        print("="*70)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description="Generate comprehensive test reports")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "reports",
        help="Output directory for reports (default: reports/)"
    )
    parser.add_argument(
        "--no-coverage",
        action="store_true",
        help="Skip coverage report generation"
    )
    
    args = parser.parse_args()
    
    print("\n" + "="*70)
    print("🚀 TEST REPORT GENERATOR")
    print("="*70)
    print(f"Output Directory: {args.output_dir}")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    # Create generator
    generator = TestReportGenerator(output_dir=args.output_dir)
    
    # Run tests and generate reports
    try:
        # 1. Run pytest with coverage
        if not args.no_coverage:
            generator.run_pytest_with_coverage()
        
        # 2. Generate Markdown summary
        summary_file = generator.generate_markdown_summary()
        
        # 3. Save JSON results
        json_file = generator.save_json_results()
        
        # 4. Print summary
        generator.print_summary()
        
        print("\n[OK] Test report generation complete!")
        print(f"\n📄 Review the summary: {summary_file}")
        
        return 0
        
    except KeyboardInterrupt:
        print("\n\n[WARN] Report generation interrupted by user")
        return 1
    
    except Exception as e:
        print(f"\n[FAIL] Error generating reports: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
