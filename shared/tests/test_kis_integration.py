"""
KIS API 통합 테스트 — 실제 KIS API 서버에 요청.

실행 방법:
    pytest shared/tests/test_kis_integration.py -v -m kis_api

주의:
    - config/kis_devlp.yaml에 유효한 인증정보 필요
    - 실제 API를 호출하므로 일일 호출 횟수 제한에 주의
    - 장중/장외 시점에 따라 일부 데이터 차이 있을 수 있음
    - conftest.py의 테스트용 env 대신 실제 .env를 로드함
"""

import os
import time
from pathlib import Path

import pandas as pd
import pytest

# .env에서 실제 KIS 인증정보를 로드 (conftest.py의 test 값을 덮어씀)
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

# KIS auth는 모듈 수준에서 config를 로드하므로 env 설정 후 import
# reload가 필요한 이유: conftest.py가 먼저 test_app_key를 설정하므로
import importlib
from shared.clients.kis.functions import kis_auth as ka
importlib.reload(ka)

# 개별 함수 모듈
from shared.clients.kis.functions import domestic_stock_functions as ds
from shared.clients.kis.functions import overseas_stock_functions as os_func
from shared.clients.kis.functions import domestic_bond_functions as bond
from shared.clients.kis.functions import etfetn_functions as etf


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture(scope="module")
def kis_auth():
    """KIS API 인증 (모듈 단위 — 테스트 파일당 1회만 인증)."""
    try:
        ka.auth(svr="prod", product="01")
    except Exception as e:
        pytest.skip(f"KIS 인증 실패 (credentials 확인 필요): {e}")
    yield ka
    # teardown 불필요 — 토큰은 자동 만료 (24h)


@pytest.fixture(autouse=True)
def rate_limit_sleep():
    """API 호출 간 rate limit 준수 (초당 20건 제한)."""
    yield
    time.sleep(0.1)


# ============================================================================
# 인증 테스트
# ============================================================================

@pytest.mark.kis_api
class TestKISAuth:
    """KIS OAuth 인증 테스트."""

    def test_auth_success(self, kis_auth):
        """인증 후 토큰이 발급되어야 한다."""
        headers = ka._getBaseHeader()
        auth_header = headers.get("authorization", "")
        assert auth_header.startswith("Bearer "), f"Bearer 토큰이 없음: {auth_header[:20]}"
        token = auth_header[7:]
        assert len(token) > 50, f"토큰 길이가 너무 짧음: {len(token)}"

    def test_auth_base_url_set(self, kis_auth):
        """인증 후 base URL이 설정되어야 한다."""
        env = ka.getTREnv()
        assert env.my_url.startswith("https://"), f"URL 형식 이상: {env.my_url}"

    def test_auth_appkey_set(self, kis_auth):
        """인증 후 appkey가 설정되어야 한다."""
        env = ka.getTREnv()
        assert env.my_app, "appkey가 비어있음"
        assert len(env.my_app) > 10, "appkey 길이가 너무 짧음"


# ============================================================================
# [국내주식] 기본시세 테스트
# ============================================================================

@pytest.mark.kis_api
class TestDomesticStockQuotations:
    """국내주식 기본시세 API 통합 테스트."""

    def test_inquire_price_samsung(self, kis_auth):
        """삼성전자(005930) 현재가 시세를 조회할 수 있어야 한다."""
        df = ds.inquire_price("real", "J", "005930")
        assert isinstance(df, pd.DataFrame), f"반환 타입 오류: {type(df)}"
        assert not df.empty, "삼성전자 시세 데이터가 비어있음"
        # 현재가(stck_prpr) 컬럼이 존재해야 함
        assert "stck_prpr" in df.columns, f"stck_prpr 컬럼 없음. columns={list(df.columns)}"
        price = int(df.iloc[0]["stck_prpr"])
        assert price > 0, f"현재가가 0 이하: {price}"

    def test_inquire_price_invalid_symbol_returns_data(self, kis_auth):
        """유효하지 않은 종목코드로 조회 시에도 에러 없이 처리되어야 한다."""
        df = ds.inquire_price("real", "J", "999999")
        assert isinstance(df, pd.DataFrame), "DataFrame이 반환되어야 함"

    def test_inquire_price_param_validation(self):
        """필수 파라미터 누락 시 ValueError가 발생해야 한다."""
        with pytest.raises(ValueError):
            ds.inquire_price("real", "", "005930")
        with pytest.raises(ValueError):
            ds.inquire_price("real", "J", "")
        with pytest.raises(ValueError):
            ds.inquire_price("", "J", "005930")

    def test_inquire_daily_price(self, kis_auth):
        """삼성전자 일별 가격 데이터를 조회할 수 있어야 한다."""
        # inquire_daily_price 함수 존재 확인 후 호출
        if not hasattr(ds, "inquire_daily_price"):
            pytest.skip("inquire_daily_price 함수 없음")
        df = ds.inquire_daily_price(
            "real", "J", "005930", "D", "0"
        )
        assert isinstance(df, pd.DataFrame)
        # 일별 데이터이므로 여러 행이 있어야 함
        assert len(df) >= 1, "일별 가격 데이터가 비어있음"


# ============================================================================
# [국내주식] 계좌 테스트
# ============================================================================

@pytest.mark.kis_api
class TestDomesticStockAccount:
    """국내주식 계좌 관련 API 통합 테스트."""

    def test_inquire_balance(self, kis_auth):
        """주식 잔고조회가 정상 동작해야 한다."""
        env = ka.getTREnv()
        df1, df2 = ds.inquire_balance(
            env_dv="real",
            cano=env.my_acct,
            acnt_prdt_cd=env.my_prod,
            afhr_flpr_yn="N",
            inqr_dvsn="02",
            unpr_dvsn="01",
            fund_sttl_icld_yn="N",
            fncg_amt_auto_rdpt_yn="N",
            prcs_dvsn="00",
        )
        assert isinstance(df1, pd.DataFrame), f"output1 타입 오류: {type(df1)}"
        assert isinstance(df2, pd.DataFrame), f"output2 타입 오류: {type(df2)}"

    def test_inquire_psbl_order(self, kis_auth):
        """매수가능조회가 정상 동작해야 한다."""
        if not hasattr(ds, "inquire_psbl_order"):
            pytest.skip("inquire_psbl_order 함수 없음")
        env = ka.getTREnv()
        df = ds.inquire_psbl_order(
            env_dv="real",
            cano=env.my_acct,
            acnt_prdt_cd=env.my_prod,
            pdno="005930",
            ord_unpr="50000",
            ord_dvsn="00",
            cma_evlu_amt_icld_yn="N",
            ovrs_icld_yn="N",
        )
        assert isinstance(df, pd.DataFrame)


# ============================================================================
# [해외주식] 시세 테스트
# ============================================================================

@pytest.mark.kis_api
class TestOverseasStockQuotations:
    """해외주식 기본시세 API 통합 테스트."""

    def test_overseas_price_apple(self, kis_auth):
        """Apple(AAPL) 현재가를 조회할 수 있어야 한다."""
        df = os_func.price(
            auth="",
            excd="NAS",
            symb="AAPL",
            env_dv="real",
        )
        assert isinstance(df, pd.DataFrame), f"반환 타입 오류: {type(df)}"
        assert not df.empty, "AAPL 시세 데이터가 비어있음"

    def test_overseas_price_param_validation(self):
        """필수 파라미터 누락 시 ValueError가 발생해야 한다."""
        with pytest.raises(ValueError):
            os_func.price(auth="", excd="", symb="AAPL")
        with pytest.raises(ValueError):
            os_func.price(auth="", excd="NAS", symb="")


# ============================================================================
# [국내주식] 순위분석 테스트
# ============================================================================

@pytest.mark.kis_api
class TestDomesticStockRanking:
    """국내주식 순위분석 API 통합 테스트."""

    def test_volume_rank(self, kis_auth):
        """거래량순위 데이터를 조회할 수 있어야 한다."""
        if not hasattr(ds, "volume_rank"):
            pytest.skip("volume_rank 함수 없음")
        df = ds.volume_rank(
            fid_cond_mrkt_div_code="J",
            fid_cond_scr_div_code="20171",
            fid_input_iscd="0000",
            fid_div_cls_code="0",
            fid_blng_cls_code="0",
            fid_trgt_cls_code="111111111",
            fid_trgt_exls_cls_code="000000",
            fid_input_price_1="",
            fid_input_price_2="",
            fid_vol_cnt="",
            fid_input_date_1="",
        )
        assert isinstance(df, pd.DataFrame)
        assert not df.empty, "거래량순위 데이터가 비어있음"


# ============================================================================
# [ETF/ETN] 시세 테스트
# ============================================================================

@pytest.mark.kis_api
class TestETFETN:
    """ETF/ETN API 통합 테스트."""

    def test_etf_price(self, kis_auth):
        """KODEX 200(069500) ETF 시세를 조회할 수 있어야 한다."""
        # ETF는 국내주식 시세 API로 조회 가능
        df = ds.inquire_price("real", "J", "069500")
        assert isinstance(df, pd.DataFrame)
        assert not df.empty, "KODEX 200 ETF 시세 데이터가 비어있음"


# ============================================================================
# API 응답 구조 검증
# ============================================================================

@pytest.mark.kis_api
class TestAPIResponseStructure:
    """KIS API 응답 구조가 올바른지 검증."""

    def test_raw_api_response(self, kis_auth):
        """_url_fetch 직접 호출 시 APIResp 객체가 반환되어야 한다."""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": "005930",
        }
        res = ka._url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            "FHKST01010100",
            "",
            params,
        )
        # APIResp 객체 메서드 검증
        assert hasattr(res, "isOK"), "isOK() 메서드 없음"
        assert hasattr(res, "getBody"), "getBody() 메서드 없음"
        assert hasattr(res, "getHeader"), "getHeader() 메서드 없음"
        assert res.isOK(), f"API 호출 실패: {res.getErrorCode()} - {res.getErrorMessage()}"

        # Body 구조 검증
        body = res.getBody()
        assert hasattr(body, "rt_cd"), "rt_cd 필드 없음"
        assert body.rt_cd == "0", f"rt_cd가 0이 아님: {body.rt_cd}"
        assert hasattr(body, "output"), "output 필드 없음"

    def test_api_header_has_tr_cont(self, kis_auth):
        """API 응답 헤더에 tr_cont 필드가 있어야 한다."""
        params = {
            "FID_COND_MRKT_DIV_CODE": "J",
            "FID_INPUT_ISCD": "005930",
        }
        res = ka._url_fetch(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            "FHKST01010100",
            "",
            params,
        )
        assert res.isOK()
        header = res.getHeader()
        assert hasattr(header, "tr_cont"), "tr_cont 헤더 필드 없음"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "kis_api"])
