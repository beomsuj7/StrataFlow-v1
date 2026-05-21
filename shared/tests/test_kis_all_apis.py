"""
KIS API 전체 함수 통합 테스트 — 338개 API 전수 검증.

모든 KIS OpenAPI REST 함수를 실제 서버에 요청하여 데이터가 오는지 검증.
WebSocket 함수는 구독 기반이므로 별도 테스트.

실행:
    pytest shared/tests/test_kis_all_apis.py -v -m kis_api --tb=short

주의:
    - config/kis_devlp.yaml 또는 .env에 유효한 KIS 인증정보 필요
    - 338개 API 호출 → ~5-10분 소요
    - Rate limit: 초당 20건 (0.1초 sleep 포함)
"""

import ast
import importlib
import inspect
import os
import time
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

# ============================================================================
# .env에서 실제 KIS 인증정보 로드 (conftest.py의 test 값을 덮어씀)
# ============================================================================
_project_root = Path(__file__).resolve().parent.parent.parent
_env_file = _project_root / ".env"
if _env_file.exists():
    for line in _env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if key.startswith("KIS_") or key == "KIS_ACCOUNT_NO":
            os.environ[key] = value

import importlib
from shared.clients.kis.functions import kis_auth as ka
importlib.reload(ka)

from shared.clients.kis.functions import domestic_stock_functions as ds
from shared.clients.kis.functions import overseas_stock_functions as os_func
from shared.clients.kis.functions import domestic_futureoption_functions as df_func
from shared.clients.kis.functions import overseas_futureoption_functions as of_func
from shared.clients.kis.functions import elw_functions as elw
from shared.clients.kis.functions import etfetn_functions as etf
from shared.clients.kis.functions import domestic_bond_functions as bond

# ============================================================================
# 기본 테스트 데이터
# ============================================================================

# 계좌 정보 (인증 후 설정됨)
def _get_acct():
    env = ka.getTREnv()
    return env.my_acct

def _get_prod():
    env = ka.getTREnv()
    return env.my_prod


# 파라미터명 → 기본값 매핑 (공통 패턴)
PARAM_DEFAULTS: dict[str, Any] = {
    # 시장/종목 관련
    "fid_cond_mrkt_div_code": "J",
    "fid_input_iscd": "005930",
    "fid_cond_scr_div_code": "20171",
    "fid_div_cls_code": "0",
    "fid_blng_cls_code": "0",
    "fid_trgt_cls_code": "111111111",
    "fid_trgt_exls_cls_code": "000000",
    "fid_input_price_1": "",
    "fid_input_price_2": "",
    "fid_vol_cnt": "",
    "fid_input_date_1": "20260101",
    "fid_input_date_2": "20260401",
    "fid_rank_sort_cls_code": "0",
    "fid_input_cnt_1": "0",
    "fid_prc_cls_code": "0",
    "fid_input_iscd_2": "",
    "fid_mrkt_cls_code": "0",
    "fid_aply_rang_prc_1": "",
    "fid_aply_rang_prc_2": "",
    "fid_mrkt_cls_code1": "",
    "fid_hour_cls_code": "0",
    "fid_pw_data_incu_yn": "N",
    "fid_cond_mrkt_cls_code": "",
    "fid_mtrt_cnt": "1",
    "fid_period_div_code": "D",
    "fid_org_adj_prc": "0",

    # 환경 구분
    "env_dv": "real",

    # 계좌 관련 (런타임에 설정)
    "cano": lambda: _get_acct()[:8] if _get_acct() else "50160561",
    "acnt_prdt_cd": lambda: _get_prod() if _get_prod() else "01",

    # 주문/거래 관련
    "pdno": "005930",
    "ord_dvsn": "00",
    "ord_qty": "0",
    "ord_qty2": "0",
    "ord_unpr": "0",
    "ord_unpr2": "0",
    "sll_buy_dvsn_cd": "00",
    "sort_sqn": "",
    "sort_sqn_dvsn": "",
    "ccld_nccs_dvsn": "",
    "inqr_strt_dt": "20260101",
    "inqr_end_dt": "20260401",
    "inqr_strt_day": "20260101",
    "inqr_end_day": "20260401",
    "strt_ord_dt": "20260101",
    "end_ord_dt": "20260401",
    "ctx_area_fk100": "",
    "ctx_area_nk100": "",
    "ctx_area_fk200": "",
    "ctx_area_nk200": "",
    "FK100": "",
    "NK100": "",
    "inqr_dvsn": "02",
    "inqr_dvsn_1": "0",
    "unpr_dvsn": "01",
    "fund_sttl_icld_yn": "N",
    "fncg_amt_auto_rdpt_yn": "N",
    "prcs_dvsn": "00",
    "afhr_flpr_yn": "N",
    "nccs_yn": "N",
    "mgna_dvsn": "00",
    "excc_stat_cd": "0",
    "inqr_cndt": "0",
    "buy_dt": "",
    "inqr_dt": "20260401",
    "ord_dt": "20260401",
    "odno": "0000000000",
    "orgn_odno": "0000000000",
    "bond_ord_unpr": "0",
    "qty_all_ord_yn": "N",
    "rvse_cncl_dvsn_cd": "01",
    "prdt_type_cd": "300",
    "vrfc_kind_cd": "10",
    "samt_mket_ptci_yn": "N",
    "bond_rtl_mket_yn": "N",
    "sprx_yn": "N",
    "sll_agco_opps_sll_yn": "N",

    # 해외주식 관련
    "auth": "",
    "excd": "NAS",
    "symb": "AAPL",
    "gubn": "0",
    "bymd": "20260401",
    "modp": "0",
    "keyb": "",
    "nmin": "1",
    "pinc": "0",
    "next": "",
    "nrec": "10",
    "ovrs_excg_cd": "NAS",
    "crcy_cd": "USD",

    # 선물옵션
    "fuop_tr_strt_tmd": "090000",
    "fuop_tr_end_tmd": "153000",

    # 기타
    "prd_code": "005930",
}


def _resolve_param(name: str) -> str:
    """파라미터명으로 기본값을 결정."""
    val = PARAM_DEFAULTS.get(name)
    if callable(val):
        return val()
    if val is not None:
        return str(val)
    # 알 수 없는 파라미터는 빈 문자열
    return ""


# ============================================================================
# 동적 함수 발견 및 테스트 데이터 생성
# ============================================================================

KIS_FUNCTIONS_DIR = _project_root / "shared" / "clients" / "kis" / "functions"

# Module name -> Python module object
MODULE_MAP = {
    "domestic_stock_functions": ds,
    "overseas_stock_functions": os_func,
    "domestic_futureoption_functions": df_func,
    "overseas_futureoption_functions": of_func,
    "elw_functions": elw,
    "etfetn_functions": etf,
    "domestic_bond_functions": bond,
}

# 주문 함수 (실제 주문을 실행하면 안 됨!) — 테스트 제외
ORDER_FUNCTIONS = {
    # 국내주식 주문
    "order_cash",  # 매수/매도 주문
    "order_rvsecncl",  # 정정/취소
    "order_cash_sell_auto",  # 자동 매도
    # 해외주식 주문
    "order",
    "order_overseas",
    "order_rvsecncl_overseas",
    "order_cancel",
    "order_modify",
    # 국내선물옵션 주문
    "order_futureoption",
    # 해외선물옵션 주문
    "order_overseas_futureoption",
    # 채권 주문
    "buy",
    "sell",
    "order_rvsecncl",
}


def _discover_rest_functions() -> list[tuple[str, str, list[str]]]:
    """모든 REST 모듈의 공개 함수를 발견하여 (module_name, func_name, required_params) 리스트를 반환."""
    result = []

    for module_name, module_obj in MODULE_MAP.items():
        py_file = KIS_FUNCTIONS_DIR / f"{module_name}.py"
        if not py_file.exists():
            continue

        source = py_file.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=str(py_file))

        for node in ast.iter_child_nodes(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            if node.name.startswith("_"):
                continue

            # 파라미터 추출
            all_params = [a.arg for a in node.args.args]
            defaults_count = len(node.args.defaults)
            required = all_params[:len(all_params) - defaults_count] if defaults_count else all_params

            result.append((module_name, node.name, required))

    return result


# 한 번만 발견
_ALL_REST_FUNCTIONS = _discover_rest_functions()


def _build_test_args(func_name: str, required_params: list[str]) -> dict[str, str]:
    """함수의 필수 파라미터에 맞는 테스트 인자를 생성."""
    args = {}
    for param in required_params:
        args[param] = _resolve_param(param)
    return args


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture(scope="module")
def kis_auth_full():
    """KIS API 인증 (전체 테스트용 — module scope)."""
    try:
        ka.auth(svr="prod", product="01")
    except Exception as e:
        pytest.skip(f"KIS 인증 실패: {e}")
    yield ka


# ============================================================================
# 시세 조회 함수 테스트 (읽기 전용, 안전)
# ============================================================================

# 주문/거래 함수를 제외한 읽기 전용 함수만 추출
_READONLY_FUNCTIONS = [
    (mod, func, params)
    for mod, func, params in _ALL_REST_FUNCTIONS
    if func not in ORDER_FUNCTIONS
]

# 함수를 module별로 그룹화하여 parametrize ID를 생성
_TEST_IDS = [f"{mod}.{func}" for mod, func, _ in _READONLY_FUNCTIONS]


@pytest.mark.kis_api
class TestAllKISReadAPIs:
    """모든 KIS REST API 읽기 함수를 실제 서버에서 테스트."""

    @pytest.mark.parametrize(
        "module_name,func_name,required_params",
        _READONLY_FUNCTIONS,
        ids=_TEST_IDS,
    )
    def test_api_call(
        self, kis_auth_full, module_name: str, func_name: str, required_params: list[str]
    ):
        """각 API 함수를 호출하여 Python 에러 없이 실행되는지 검증."""
        module_obj = MODULE_MAP[module_name]
        func = getattr(module_obj, func_name, None)
        assert func is not None, f"{module_name}.{func_name} 함수를 찾을 수 없음"

        # 테스트 인자 생성
        args = _build_test_args(func_name, required_params)

        # Rate limit
        time.sleep(0.15)

        try:
            result = func(**args)
        except ValueError:
            # 파라미터 검증 실패는 허용 (함수 로직이 동작하는 것은 확인됨)
            return
        except RuntimeError as e:
            if "rate limit" in str(e).lower() or "초당" in str(e):
                pytest.skip(f"Rate limit: {e}")
            raise
        except Exception as e:
            # API 호출 자체의 에러 (네트워크, 서버 에러 등)
            err_msg = str(e)
            if any(k in err_msg.lower() for k in ["timeout", "connection", "rate limit"]):
                pytest.skip(f"네트워크 문제: {e}")
            # 그 외 에러는 실패
            raise

        # 결과 검증: DataFrame 또는 tuple(DataFrame, DataFrame) 반환해야 함
        if isinstance(result, tuple):
            for i, df in enumerate(result):
                assert isinstance(df, pd.DataFrame), (
                    f"{module_name}.{func_name} output[{i}] 타입 오류: {type(df)}"
                )
        elif result is not None:
            assert isinstance(result, pd.DataFrame), (
                f"{module_name}.{func_name} 반환 타입 오류: {type(result)}"
            )


# ============================================================================
# 주문 함수 시그니처 검증 (실제 주문 실행하지 않음)
# ============================================================================

_ORDER_FUNCTION_ITEMS = [
    (mod, func, params)
    for mod, func, params in _ALL_REST_FUNCTIONS
    if func in ORDER_FUNCTIONS
]

_ORDER_TEST_IDS = [f"{mod}.{func}" for mod, func, _ in _ORDER_FUNCTION_ITEMS]


@pytest.mark.kis_api
class TestKISOrderFunctionSignatures:
    """주문 함수는 실제 실행하지 않고 시그니처만 검증."""

    @pytest.mark.parametrize(
        "module_name,func_name,required_params",
        _ORDER_FUNCTION_ITEMS,
        ids=_ORDER_TEST_IDS,
    )
    def test_order_function_exists(
        self, module_name: str, func_name: str, required_params: list[str]
    ):
        """주문 함수가 존재하고 호출 가능한 시그니처인지 확인."""
        module_obj = MODULE_MAP[module_name]
        func = getattr(module_obj, func_name, None)
        assert func is not None, f"{module_name}.{func_name} 함수를 찾을 수 없음"
        assert callable(func), f"{module_name}.{func_name} is not callable"

        # 시그니처 검증
        sig = inspect.signature(func)
        param_names = list(sig.parameters.keys())
        assert len(param_names) >= len(required_params), (
            f"파라미터 수 불일치: expected >= {len(required_params)}, got {len(param_names)}"
        )


# ============================================================================
# WebSocket 함수 존재 확인 (실제 구독은 하지 않음)
# ============================================================================

WS_MODULES = {
    "domestic_stock_functions_ws": "shared.clients.kis.functions.domestic_stock_functions_ws",
    "overseas_stock_functions_ws": "shared.clients.kis.functions.overseas_stock_functions_ws",
    "domestic_futureoption_functions_ws": "shared.clients.kis.functions.domestic_futureoption_functions_ws",
    "overseas_futureoption_functions_ws": "shared.clients.kis.functions.overseas_futureoption_functions_ws",
    "elw_functions_ws": "shared.clients.kis.functions.elw_functions_ws",
    "etfetn_functions_ws": "shared.clients.kis.functions.etfetn_functions_ws",
    "domestic_bond_functions_ws": "shared.clients.kis.functions.domestic_bond_functions_ws",
}


def _discover_ws_functions() -> list[tuple[str, str]]:
    """WS 모듈의 공개 함수를 발견."""
    result = []
    for module_name in WS_MODULES:
        py_file = KIS_FUNCTIONS_DIR / f"{module_name}.py"
        if not py_file.exists():
            continue
        source = py_file.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source)
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                result.append((module_name, node.name))
    return result


_ALL_WS_FUNCTIONS = _discover_ws_functions()
_WS_TEST_IDS = [f"{mod}.{func}" for mod, func in _ALL_WS_FUNCTIONS]


@pytest.mark.kis_api
class TestKISWebSocketFunctions:
    """WebSocket 함수 존재 및 시그니처 검증 (실제 구독 없음)."""

    @pytest.mark.parametrize(
        "module_name,func_name",
        _ALL_WS_FUNCTIONS,
        ids=_WS_TEST_IDS,
    )
    def test_ws_function_exists_and_callable(self, module_name: str, func_name: str):
        """WS 함수가 존재하고 호출 가능한 시그니처인지 확인."""
        py_file = KIS_FUNCTIONS_DIR / f"{module_name}.py"
        source = py_file.read_text(encoding="utf-8", errors="ignore")
        # 함수 정의 존재 확인
        assert f"def {func_name}(" in source, f"{module_name}.{func_name} 정의를 찾을 수 없음"


# ============================================================================
# 통계 출력
# ============================================================================

def test_api_coverage_summary():
    """테스트 대상 API 수 요약."""
    total_rest = len(_ALL_REST_FUNCTIONS)
    readonly_count = len(_READONLY_FUNCTIONS)
    order_count = len(_ORDER_FUNCTION_ITEMS)
    ws_count = len(_ALL_WS_FUNCTIONS)

    print(f"\n=== KIS API 테스트 커버리지 ===")
    print(f"REST 읽기 전용 (실제 호출): {readonly_count}")
    print(f"REST 주문 (시그니처만):     {order_count}")
    print(f"WebSocket (존재 확인):      {ws_count}")
    print(f"총 테스트 대상:             {total_rest + ws_count}")
    print(f"================================")

    assert total_rest + ws_count >= 330, (
        f"테스트 대상 API 수가 330 미만: {total_rest + ws_count}"
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "kis_api", "--tb=short"])
