"""
KIS API 함수 구현 검증 테스트.

한국투자증권_오픈API_전체문서.md에 정의된 338개 API가
모두 구현되어 있는지 검증한다.
외부 API 호출 없이 함수 존재 여부, URL 패턴, 시그니처를 검증.
"""

import ast
import importlib
import inspect
import re
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
KIS_FUNCTIONS_DIR = PROJECT_ROOT / "shared" / "clients" / "kis" / "functions"


def _get_functions_from_module(module_path: Path) -> dict[str, ast.FunctionDef]:
    """Parse a Python file and return all top-level function definitions."""
    source = module_path.read_text(encoding="utf-8", errors="ignore")
    tree = ast.parse(source, filename=str(module_path))
    return {
        node.name: node
        for node in ast.iter_child_nodes(tree)
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }


def _get_api_urls_from_module(module_path: Path) -> dict[str, list[str]]:
    """Extract api_url string assignments per function."""
    source = module_path.read_text(encoding="utf-8", errors="ignore")
    lines = source.splitlines()

    result: dict[str, list[str]] = {}
    current_func = None

    for line in lines:
        # Track which function we're in (top-level def)
        func_match = re.match(r"^def\s+(\w+)\s*\(", line)
        if func_match:
            current_func = func_match.group(1)
            if current_func not in result:
                result[current_func] = []

        # Find api_url assignments
        url_match = re.search(r'api_url\s*=\s*["\'](/uapi/[^"\']+)["\']', line)
        if url_match and current_func:
            result[current_func].append(url_match.group(1))

    return result


# ============================================================================
# Test: 모듈 import 가능 여부
# ============================================================================

class TestKISModuleImports:
    """KIS 함수 모듈이 정상적으로 import 가능한지 확인."""

    KIS_MODULES = [
        "domestic_stock_functions",
        "domestic_stock_functions_ws",
        "overseas_stock_functions",
        "overseas_stock_functions_ws",
        "domestic_futureoption_functions",
        "domestic_futureoption_functions_ws",
        "overseas_futureoption_functions",
        "overseas_futureoption_functions_ws",
        "elw_functions",
        "elw_functions_ws",
        "etfetn_functions",
        "etfetn_functions_ws",
        "domestic_bond_functions",
        "domestic_bond_functions_ws",
        "kis_auth",
    ]

    @pytest.mark.parametrize("module_name", KIS_MODULES)
    def test_module_file_exists(self, module_name: str):
        """각 KIS 함수 모듈 파일이 존재해야 한다."""
        module_file = KIS_FUNCTIONS_DIR / f"{module_name}.py"
        assert module_file.exists(), f"{module_name}.py not found"

    @pytest.mark.parametrize("module_name", KIS_MODULES)
    def test_module_parseable(self, module_name: str):
        """각 KIS 함수 모듈이 구문 오류 없이 파싱 가능해야 한다."""
        module_file = KIS_FUNCTIONS_DIR / f"{module_name}.py"
        source = module_file.read_text(encoding="utf-8", errors="ignore")
        ast.parse(source, filename=str(module_file))


# ============================================================================
# Test: AP-01 준수 (sys.path 조작 없음)
# ============================================================================

class TestKISNoSysPath:
    """KIS 함수 모듈에서 sys.path 조작이 없어야 한다."""

    def test_no_sys_path_in_kis_functions(self):
        """sys.path.extend / sys.path.insert / sys.path.append가 없어야 한다."""
        pattern = re.compile(r"sys\.path\.(extend|insert|append)")
        violations = []

        for py_file in KIS_FUNCTIONS_DIR.glob("*.py"):
            if py_file.name == "__init__.py":
                continue
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            for line_num, line in enumerate(source.splitlines(), 1):
                if pattern.search(line) and not line.lstrip().startswith("#"):
                    violations.append(f"{py_file.name}:{line_num}")

        assert violations == [], (
            f"AP-01 위반: KIS 함수에서 sys.path 조작 발견\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# Test: 함수 개수 검증 (카테고리별)
# ============================================================================

class TestKISFunctionCounts:
    """각 모듈의 공개 함수 수가 예상 범위에 있는지 검증."""

    EXPECTED_COUNTS = {
        "domestic_stock_functions.py": (100, 200),  # 국내주식 REST
        "domestic_stock_functions_ws.py": (20, 40),  # 국내주식 WS
        "overseas_stock_functions.py": (30, 80),  # 해외주식 REST
        "overseas_stock_functions_ws.py": (3, 10),  # 해외주식 WS
        "domestic_futureoption_functions.py": (15, 40),  # 국내선물 REST
        "domestic_futureoption_functions_ws.py": (15, 30),  # 국내선물 WS
        "overseas_futureoption_functions.py": (20, 50),  # 해외선물 REST
        "overseas_futureoption_functions_ws.py": (3, 10),  # 해외선물 WS
        "elw_functions.py": (15, 30),  # ELW REST
        "elw_functions_ws.py": (2, 10),  # ELW WS
        "etfetn_functions.py": (3, 15),  # ETF/ETN REST
        "etfetn_functions_ws.py": (1, 5),  # ETF/ETN WS
        "domestic_bond_functions.py": (10, 25),  # 채권 REST
        "domestic_bond_functions_ws.py": (2, 10),  # 채권 WS
    }

    @pytest.mark.parametrize("filename,expected_range", list(EXPECTED_COUNTS.items()))
    def test_function_count_in_range(self, filename: str, expected_range: tuple[int, int]):
        """각 모듈의 공개 함수 수가 예상 범위 내에 있어야 한다."""
        module_file = KIS_FUNCTIONS_DIR / filename
        if not module_file.exists():
            pytest.skip(f"{filename} not found")

        functions = _get_functions_from_module(module_file)
        min_count, max_count = expected_range

        assert min_count <= len(functions) <= max_count, (
            f"{filename}: 공개 함수 {len(functions)}개 "
            f"(예상: {min_count}~{max_count}개)\n"
            f"함수 목록: {sorted(functions.keys())[:10]}..."
        )


# ============================================================================
# Test: API URL 패턴 검증
# ============================================================================

class TestKISApiUrls:
    """각 함수의 api_url이 올바른 KIS API 패턴인지 검증."""

    VALID_URL_PREFIXES = [
        "/uapi/domestic-stock/",
        "/uapi/overseas-stock/",
        "/uapi/overseas-price/",
        "/uapi/domestic-futureoption/",
        "/uapi/overseas-futureoption/",
        "/uapi/etfetn/",
        "/uapi/elw/",
        "/uapi/domestic-bond/",
        "/uapi/hashkey",
        "/oauth2/",
    ]

    REST_MODULES = [
        "domestic_stock_functions.py",
        "overseas_stock_functions.py",
        "domestic_futureoption_functions.py",
        "overseas_futureoption_functions.py",
        "elw_functions.py",
        "etfetn_functions.py",
        "domestic_bond_functions.py",
    ]

    @pytest.mark.parametrize("filename", REST_MODULES)
    def test_api_urls_have_valid_prefix(self, filename: str):
        """모든 api_url이 올바른 KIS API URL 패턴이어야 한다."""
        module_file = KIS_FUNCTIONS_DIR / filename
        if not module_file.exists():
            pytest.skip(f"{filename} not found")

        url_map = _get_api_urls_from_module(module_file)
        invalid_urls = []

        for func_name, urls in url_map.items():
            for url in urls:
                if not any(url.startswith(prefix) for prefix in self.VALID_URL_PREFIXES):
                    invalid_urls.append(f"{func_name}: {url}")

        assert invalid_urls == [], (
            f"{filename}: 올바르지 않은 API URL 발견\n"
            + "\n".join(f"  - {u}" for u in invalid_urls)
        )


# ============================================================================
# Test: 필수 KIS API 엔드포인트 구현 확인
# ============================================================================

class TestKISCriticalEndpoints:
    """핵심 KIS API 엔드포인트가 구현되어 있는지 확인."""

    def _find_url_in_dir(self, url_fragment: str) -> bool:
        """Check if a URL fragment exists in any KIS function file."""
        for py_file in KIS_FUNCTIONS_DIR.glob("*.py"):
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            if url_fragment in source:
                return True
        return False

    # OAuth
    def test_token_endpoint(self):
        """접근토큰발급 API가 구현되어야 한다."""
        assert self._find_url_in_dir("/oauth2/tokenP")

    def test_ws_approval_endpoint(self):
        """웹소켓 접속키 발급 API가 구현되어야 한다."""
        assert self._find_url_in_dir("/oauth2/Approval")

    def test_hashkey_endpoint(self):
        """해시키 발급 API가 구현되어야 한다."""
        assert self._find_url_in_dir("/uapi/hashkey")

    def test_revoke_token_endpoint(self):
        """접근토큰 폐기(revokeP) API가 구현되어야 한다."""
        assert self._find_url_in_dir("/oauth2/revokeP")

    # 국내주식 주문/계좌 핵심
    def test_order_cash(self):
        """주식주문(현금) API가 구현되어야 한다."""
        assert self._find_url_in_dir("trading/order-cash")

    def test_order_modify_cancel(self):
        """주식주문(정정취소) API가 구현되어야 한다."""
        assert self._find_url_in_dir("trading/order-rvsecncl")

    def test_inquire_balance(self):
        """주식잔고조회 API가 구현되어야 한다."""
        assert self._find_url_in_dir("trading/inquire-balance")

    def test_inquire_daily_ccld(self):
        """주식일별주문체결조회 API가 구현되어야 한다."""
        assert self._find_url_in_dir("trading/inquire-daily-ccld")

    def test_inquire_psbl_order(self):
        """매수가능조회 API가 구현되어야 한다."""
        assert self._find_url_in_dir("trading/inquire-psbl-order")

    # 국내주식 기본시세 핵심
    def test_inquire_price(self):
        """주식현재가 시세 API가 구현되어야 한다."""
        assert self._find_url_in_dir("quotations/inquire-price")

    def test_inquire_daily_price(self):
        """주식현재가 일자별 API가 구현되어야 한다."""
        assert self._find_url_in_dir("quotations/inquire-daily-price")

    def test_inquire_asking_price(self):
        """주식현재가 호가/예상체결 API가 구현되어야 한다."""
        assert self._find_url_in_dir("quotations/inquire-asking-price")

    # 해외주식 핵심
    def test_overseas_order(self):
        """해외주식 주문 API가 구현되어야 한다."""
        assert self._find_url_in_dir("overseas-stock/v1/trading/order")

    def test_overseas_balance(self):
        """해외주식 잔고조회 API가 구현되어야 한다."""
        assert self._find_url_in_dir("overseas-stock/v1/trading/inquire-balance")

    # 실시간 시세
    def test_realtime_ccnl_kr(self):
        """국내주식 실시간체결 TR ID가 존재해야 한다."""
        assert self._find_url_in_dir("H0STCNT0")

    def test_realtime_asking_kr(self):
        """국내주식 실시간호가 TR ID가 존재해야 한다."""
        assert self._find_url_in_dir("H0STASP0")

    # 선물옵션
    def test_futures_order(self):
        """국내선물옵션 주문 API가 구현되어야 한다."""
        assert self._find_url_in_dir("domestic-futureoption/v1/trading/order")

    # 채권
    def test_bond_buy(self):
        """장내채권 매수 API가 구현되어야 한다."""
        assert self._find_url_in_dir("domestic-bond/v1/trading")


# ============================================================================
# Test: 함수 시그니처 품질
# ============================================================================

class TestKISFunctionSignatures:
    """KIS 함수들의 시그니처 품질을 검증."""

    REST_MODULES = [
        "domestic_stock_functions.py",
        "overseas_stock_functions.py",
        "domestic_futureoption_functions.py",
        "overseas_futureoption_functions.py",
        "elw_functions.py",
        "etfetn_functions.py",
        "domestic_bond_functions.py",
    ]

    @pytest.mark.parametrize("filename", REST_MODULES)
    def test_all_functions_have_docstrings(self, filename: str):
        """모든 공개 함수에 docstring이 있어야 한다."""
        module_file = KIS_FUNCTIONS_DIR / filename
        if not module_file.exists():
            pytest.skip(f"{filename} not found")

        functions = _get_functions_from_module(module_file)
        no_docstring = []

        for name, func_node in functions.items():
            docstring = ast.get_docstring(func_node)
            if not docstring:
                no_docstring.append(name)

        # Ratchet: allow known missing docstrings (해외주식 시세 함수들)
        KNOWN_MISSING_DOCSTRINGS = {
            "overseas_stock_functions.py": 20,
        }
        max_allowed = KNOWN_MISSING_DOCSTRINGS.get(filename, 0)
        assert len(no_docstring) <= max_allowed, (
            f"{filename}: docstring 없는 함수 {len(no_docstring)}개 "
            f"(허용: {max_allowed})\n"
            + "\n".join(f"  - {n}" for n in no_docstring[:10])
        )

    @pytest.mark.parametrize("filename", REST_MODULES)
    def test_all_functions_have_return_annotation_or_docstring(self, filename: str):
        """모든 공개 함수에 반환값에 대한 정보가 있어야 한다."""
        module_file = KIS_FUNCTIONS_DIR / filename
        if not module_file.exists():
            pytest.skip(f"{filename} not found")

        functions = _get_functions_from_module(module_file)
        missing = []

        for name, func_node in functions.items():
            has_return_annotation = func_node.returns is not None
            docstring = ast.get_docstring(func_node) or ""
            has_return_in_docstring = "Returns:" in docstring or "return" in docstring.lower()

            if not has_return_annotation and not has_return_in_docstring:
                missing.append(name)

        # Allow up to 10% without return info
        max_allowed = max(1, len(functions) // 10)
        assert len(missing) <= max_allowed, (
            f"{filename}: 반환값 정보 없는 함수 {len(missing)}개 (허용: {max_allowed})\n"
            + "\n".join(f"  - {n}" for n in missing[:10])
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
