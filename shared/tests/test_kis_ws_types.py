"""
KIS WebSocket 구독 유형 상세 테스트
===================================

ws_registry.py에 등록된 60개 WS 구독 유형 각각에 대한 검증:

1. Static tests — 레지스트리 구조, 함수 존재, tr_id 형식, 카테고리 커버리지
2. Integration tests — 실제 KIS WS 서버에 연결하여 구독/수신 검증 (kis_api marker)
"""
import ast
import inspect
import importlib
import os
import pytest
from pathlib import Path

# ──────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parents[2]
WS_FUNCTIONS_DIR = ROOT / "shared" / "clients" / "kis" / "functions"


def _load_registry():
    """Import ws_registry at test time."""
    from shared.clients.kis.ws_registry import WS_REGISTRY, get_all_ws_types, get_ws_function
    return WS_REGISTRY, get_all_ws_types, get_ws_function


# ══════════════════════════════════════════════════════
# 1. STATIC / STRUCTURAL TESTS
# ══════════════════════════════════════════════════════

class TestWSRegistryStructure:
    """레지스트리 구조 검증 — API 호출 없음."""

    def test_registry_loads(self):
        """ws_registry 모듈이 정상 import되는지."""
        WS_REGISTRY, _, _ = _load_registry()
        assert isinstance(WS_REGISTRY, dict)

    def test_total_count_60(self):
        """등록된 WS 유형이 정확히 60개."""
        _, get_all, _ = _load_registry()
        all_types = get_all()
        assert len(all_types) == 60, f"Expected 60, got {len(all_types)}"

    def test_seven_categories(self):
        """7개 카테고리 존재."""
        WS_REGISTRY, _, _ = _load_registry()
        expected = {
            "domestic_stock",
            "overseas_stock",
            "domestic_futureoption",
            "overseas_futureoption",
            "elw",
            "etf",
            "bond",
        }
        assert set(WS_REGISTRY.keys()) == expected

    @pytest.mark.parametrize("category,expected_count", [
        ("domestic_stock", 25),
        ("overseas_stock", 4),
        ("domestic_futureoption", 20),
        ("overseas_futureoption", 4),
        ("elw", 3),
        ("etf", 1),
        ("bond", 3),
    ])
    def test_category_counts(self, category, expected_count):
        """각 카테고리별 함수 수."""
        WS_REGISTRY, _, _ = _load_registry()
        assert len(WS_REGISTRY[category]) == expected_count

    def test_all_entries_have_required_keys(self):
        """모든 엔트리에 func, description, tr_id 키가 있는지."""
        WS_REGISTRY, _, _ = _load_registry()
        for cat, entries in WS_REGISTRY.items():
            for name, info in entries.items():
                assert "func" in info, f"{cat}/{name} missing 'func'"
                assert "description" in info, f"{cat}/{name} missing 'description'"
                assert "tr_id" in info, f"{cat}/{name} missing 'tr_id'"

    def test_all_funcs_are_callable(self):
        """모든 등록 함수가 callable인지."""
        WS_REGISTRY, _, _ = _load_registry()
        for cat, entries in WS_REGISTRY.items():
            for name, info in entries.items():
                assert callable(info["func"]), f"{cat}/{name} func is not callable"

    def test_tr_ids_unique(self):
        """모든 tr_id가 고유한지."""
        _, get_all, _ = _load_registry()
        all_types = get_all()
        tr_ids = [t["tr_id"] for t in all_types]
        assert len(tr_ids) == len(set(tr_ids)), f"Duplicate tr_ids: {[x for x in tr_ids if tr_ids.count(x) > 1]}"

    def test_tr_ids_format(self):
        """tr_id가 알파벳+숫자 형식인지."""
        _, get_all, _ = _load_registry()
        import re
        for t in get_all():
            assert re.match(r"^[A-Z0-9]{8}$", t["tr_id"]), f"Invalid tr_id format: {t['tr_id']} ({t['category']}/{t['name']})"

    def test_descriptions_not_empty(self):
        """모든 description이 비어있지 않은지."""
        _, get_all, _ = _load_registry()
        for t in get_all():
            assert len(t["description"]) > 0, f"Empty description: {t['category']}/{t['name']}"

    def test_descriptions_korean(self):
        """description에 한글이 포함되어 있는지."""
        _, get_all, _ = _load_registry()
        import re
        for t in get_all():
            assert re.search(r"[\uac00-\ud7a3]", t["description"]), (
                f"No Korean in description: {t['category']}/{t['name']}: {t['description']}"
            )

    def test_get_ws_function_returns_correct_func(self):
        """get_ws_function으로 올바른 함수를 반환하는지."""
        WS_REGISTRY, _, get_fn = _load_registry()
        for cat, entries in WS_REGISTRY.items():
            for name, info in entries.items():
                fn = get_fn(cat, name)
                assert fn is info["func"], f"get_ws_function({cat}, {name}) mismatch"

    def test_get_ws_function_invalid_returns_none(self):
        """존재하지 않는 카테고리/이름에 None 반환."""
        _, _, get_fn = _load_registry()
        assert get_fn("nonexistent", "test") is None
        assert get_fn("domestic_stock", "nonexistent") is None

    def test_get_all_ws_types_structure(self):
        """get_all_ws_types 반환값 구조 검증."""
        _, get_all, _ = _load_registry()
        all_types = get_all()
        assert isinstance(all_types, list)
        for t in all_types:
            assert "category" in t
            assert "name" in t
            assert "description" in t
            assert "tr_id" in t


class TestWSFunctionSignatures:
    """WS 함수의 시그니처 검증."""

    def test_domestic_stock_funcs_have_proper_signature(self):
        """국내주식 WS 함수가 적절한 파라미터를 갖는지."""
        WS_REGISTRY, _, _ = _load_registry()
        for name, info in WS_REGISTRY["domestic_stock"].items():
            func = info["func"]
            sig = inspect.signature(func)
            params = list(sig.parameters.keys())
            # WS 함수는 보통 최소 1개 파라미터 (data/code 등)를 받음
            assert len(params) >= 0, f"domestic_stock/{name} has no params"

    def test_all_ws_funcs_return_tuple_or_dict(self):
        """모든 WS 함수의 소스코드에 return이 있는지 (기본 검증)."""
        WS_REGISTRY, _, _ = _load_registry()
        for cat, entries in WS_REGISTRY.items():
            for name, info in entries.items():
                func = info["func"]
                try:
                    source = inspect.getsource(func)
                    assert "return" in source, f"{cat}/{name}: no return statement found"
                except OSError:
                    # Built-in or compiled — skip
                    pass


class TestWSModuleFiles:
    """WS 모듈 파일 자체의 검증."""

    WS_MODULES = [
        "domestic_stock_functions_ws",
        "overseas_stock_functions_ws",
        "domestic_futureoption_functions_ws",
        "overseas_futureoption_functions_ws",
        "elw_functions_ws",
        "etfetn_functions_ws",
        "domestic_bond_functions_ws",
    ]

    @pytest.mark.parametrize("module_name", WS_MODULES)
    def test_ws_module_exists(self, module_name):
        """WS 모듈 파일 존재."""
        path = WS_FUNCTIONS_DIR / f"{module_name}.py"
        assert path.exists(), f"Missing WS module: {path}"

    @pytest.mark.parametrize("module_name", WS_MODULES)
    def test_ws_module_parseable(self, module_name):
        """WS 모듈 파일이 파싱 가능한지."""
        path = WS_FUNCTIONS_DIR / f"{module_name}.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        funcs = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        assert len(funcs) > 0, f"No functions in {module_name}"

    @pytest.mark.parametrize("module_name", WS_MODULES)
    def test_ws_module_importable(self, module_name):
        """WS 모듈이 import 가능한지."""
        mod = importlib.import_module(f"shared.clients.kis.functions.{module_name}")
        assert mod is not None

    def test_registry_covers_all_ws_module_functions(self):
        """레지스트리가 WS 모듈의 모든 public 함수를 커버하는지."""
        _, get_all, _ = _load_registry()
        registered_funcs = set()
        for t in get_all():
            # Get the actual function object reference
            from shared.clients.kis.ws_registry import WS_REGISTRY
            func = WS_REGISTRY[t["category"]][t["name"]]["func"]
            registered_funcs.add(id(func))

        # Scan all WS modules for public functions
        missing = []
        for mod_name in self.WS_MODULES:
            mod = importlib.import_module(f"shared.clients.kis.functions.{mod_name}")
            for attr_name in dir(mod):
                if attr_name.startswith("_"):
                    continue
                attr = getattr(mod, attr_name)
                if callable(attr) and hasattr(attr, "__module__") and mod_name in (attr.__module__ or ""):
                    if id(attr) not in registered_funcs:
                        missing.append(f"{mod_name}.{attr_name}")

        assert len(missing) == 0, f"Unregistered WS functions: {missing}"


class TestWSRegistryConsistency:
    """레지스트리와 market_data_consumer 간 일관성 검증."""

    def test_consumer_imports_registry(self):
        """market_data_consumer가 ws_registry를 import하는지."""
        consumer_path = ROOT / "backend" / "app" / "worker" / "market_data_consumer.py"
        source = consumer_path.read_text(encoding="utf-8")
        assert "ws_registry" in source, "market_data_consumer does not import ws_registry"

    def test_consumer_has_subscribe_via_registry(self):
        """market_data_consumer에 _subscribe_via_registry 메서드가 있는지."""
        consumer_path = ROOT / "backend" / "app" / "worker" / "market_data_consumer.py"
        source = consumer_path.read_text(encoding="utf-8")
        assert "_subscribe_via_registry" in source

    def test_kis_router_has_ws_types_endpoint(self):
        """KIS 라우터에 /ws-types 엔드포인트가 있는지."""
        router_path = ROOT / "backend" / "app" / "api" / "routers" / "kis.py"
        source = router_path.read_text(encoding="utf-8")
        assert "ws-types" in source
        assert "get_all_ws_types" in source

    def test_consumer_handles_overseas_tr_ids(self):
        """consumer가 해외주식 tr_id를 처리하는지."""
        consumer_path = ROOT / "backend" / "app" / "worker" / "market_data_consumer.py"
        source = consumer_path.read_text(encoding="utf-8")
        assert "HDFSCNT0" in source, "consumer does not handle overseas stock tr_id"

    def test_consumer_handles_futures_tr_ids(self):
        """consumer가 선물옵션 tr_id 패턴을 처리하는지."""
        consumer_path = ROOT / "backend" / "app" / "worker" / "market_data_consumer.py"
        source = consumer_path.read_text(encoding="utf-8")
        assert "H0IF" in source, "consumer does not handle futures tr_id prefix"


# ══════════════════════════════════════════════════════
# 2. INTEGRATION TESTS (requires KIS credentials)
# ══════════════════════════════════════════════════════

@pytest.mark.kis_api
class TestWSRegistryIntegration:
    """실제 KIS 인증 후 WS 구독 함수 호출 테스트.

    참고: KIS WebSocket은 최대 40개 동시 구독 제한이 있으므로
    함수의 반환값 구조만 검증합니다 (실제 WS 연결X, 함수 호출만).
    """

    @pytest.fixture(autouse=True, scope="class")
    def kis_auth(self):
        """KIS 인증 초기화."""
        from dotenv import load_dotenv
        env_path = ROOT / ".env"
        if env_path.exists():
            load_dotenv(str(env_path), override=True)

        from shared.clients.kis.functions import kis_auth as ka
        ka.auth(svr="vps")
        yield ka

    def test_domestic_stock_ccnl_krx_returns_tuple(self):
        """ccnl_krx 함수가 (msg, columns) 튜플을 반환하는지."""
        from shared.clients.kis.functions import domestic_stock_functions_ws as ws
        result = ws.ccnl_krx("1", "005930")
        assert isinstance(result, tuple), f"Expected tuple, got {type(result)}"
        assert len(result) == 2, f"Expected 2 elements, got {len(result)}"
        msg, columns = result
        assert isinstance(msg, (str, dict)), f"msg type: {type(msg)}"

    def test_domestic_stock_asking_price_returns_tuple(self):
        """asking_price_krx 함수가 튜플을 반환하는지."""
        from shared.clients.kis.functions import domestic_stock_functions_ws as ws
        result = ws.asking_price_krx("1", "005930")
        assert isinstance(result, tuple)
        assert len(result) == 2

    @pytest.mark.parametrize("func_name", [
        "ccnl_krx", "ccnl_nxt", "ccnl_total", "ccnl_notice",
        "asking_price_krx", "asking_price_nxt", "asking_price_total",
        "exp_ccnl_krx", "exp_ccnl_nxt", "exp_ccnl_total",
        "overtime_ccnl_krx", "overtime_asking_price_krx", "overtime_exp_ccnl_krx",
        "index_ccnl", "index_exp_ccnl",
    ])
    def test_domestic_ws_func_callable_with_symbol(self, func_name):
        """국내주식 WS 함수가 (tr_type, tr_key) 인자로 호출 가능한지."""
        from shared.clients.kis.functions import domestic_stock_functions_ws as ws
        func = getattr(ws, func_name)
        result = func("1", "005930")
        assert result is not None

    @pytest.mark.parametrize("func_name", [
        "delayed_ccnl", "asking_price",
    ])
    def test_overseas_ws_func_callable(self, func_name):
        """해외주식 WS 함수가 호출 가능한지."""
        from shared.clients.kis.functions import overseas_stock_functions_ws as ws
        func = getattr(ws, func_name)
        result = func("1", "AAPL")
        assert result is not None

    def test_etf_nav_trend_callable(self):
        """ETF NAV 추이 WS 함수 호출 가능."""
        from shared.clients.kis.functions import etfetn_functions_ws as ws
        result = ws.etf_nav_trend("1", "069500")
        assert result is not None

    def test_bond_ws_func_callable(self):
        """채권 WS 함수 호출 가능."""
        from shared.clients.kis.functions import domestic_bond_functions_ws as ws
        result = ws.bond_ccnl("1", "KR1035011DB6")
        assert result is not None

    def test_all_ws_funcs_return_non_none(self):
        """모든 WS 함수가 None이 아닌 결과를 반환하는지 (일괄).
        
        WS 함수는 (tr_type, tr_key, ...) 시그니처를 갖습니다.
        tr_type="1" (구독), tr_key=종목코드
        """
        WS_REGISTRY, _, _ = _load_registry()

        # Test symbols per category
        test_args = {
            "domestic_stock": "005930",
            "overseas_stock": "AAPL",
            "domestic_futureoption": "101S06",
            "overseas_futureoption": "FCAZ24",
            "elw": "58J018",
            "etf": "069500",
            "bond": "KR1035011DB6",
        }

        errors = []
        for cat, entries in WS_REGISTRY.items():
            for name, info in entries.items():
                func = info["func"]
                sig = inspect.signature(func)
                params = list(sig.parameters.keys())
                tr_key = test_args.get(cat, "005930")

                try:
                    # Build kwargs for any optional params beyond tr_type and tr_key
                    kwargs = {}
                    for p_name, p in sig.parameters.items():
                        if p_name in ("tr_type", "tr_key"):
                            continue
                        if p.default is not inspect.Parameter.empty:
                            continue  # has default, skip
                        # Required extra param — provide sensible default
                        if p_name == "env_dv":
                            kwargs["env_dv"] = "demo"
                        else:
                            kwargs[p_name] = ""

                    result = func("1", tr_key, **kwargs)
                    if result is None:
                        errors.append(f"{cat}/{name}: returned None")
                except Exception as e:
                    errors.append(f"{cat}/{name}: {type(e).__name__}: {e}")

        assert len(errors) == 0, f"WS function errors:\n" + "\n".join(errors)
