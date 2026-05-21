"""
DART Disclosure Crawler Tests

DART 공시 크롤러의 포괄적인 테스트:
1. 공시 분류 (유상증자, 무상증자, 배당)
2. API 통신 (정상/오류 케이스)
3. 크롤러 동작 (신규 공시 감지)
4. 통계 수집
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from crawler.app.collectors.dart_disclosure import (
    DARTClient,
    DARTConfig,
    DARTDisclosureCrawler,
    DisclosureType,
    DisclosureReport,
    DisclosureDetail,
    create_dart_crawler,
)


class TestDisclosureType:
    """공시 유형 테스트"""
    
    def test_disclosure_types(self):
        """공시 유형 정의"""
        assert DisclosureType.CAPITAL_INCREASE_PAID.value == "paid_capital_increase"
        assert DisclosureType.CAPITAL_INCREASE_FREE.value == "free_capital_increase"
        assert DisclosureType.CASH_DIVIDEND.value == "cash_dividend"
        assert DisclosureType.STOCK_DIVIDEND.value == "stock_dividend"


class TestDARTConfig:
    """DART 설정 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = DARTConfig(api_key="test_key")
        
        assert config.api_key == "test_key"
        assert config.check_interval_seconds == 300
        assert config.lookback_days == 1
    
    def test_default_target_types(self):
        """기본 수집 대상"""
        config = DARTConfig(api_key="test_key")
        
        assert DisclosureType.CAPITAL_INCREASE_PAID in config.target_disclosure_types
        assert DisclosureType.CAPITAL_INCREASE_FREE in config.target_disclosure_types
        assert DisclosureType.CASH_DIVIDEND in config.target_disclosure_types
    
    def test_custom_target_types(self):
        """커스텀 수집 대상"""
        config = DARTConfig(
            api_key="test_key",
            target_disclosure_types=[DisclosureType.MERGER],
        )
        
        assert len(config.target_disclosure_types) == 1
        assert DisclosureType.MERGER in config.target_disclosure_types


class TestDARTClient:
    """DART 클라이언트 테스트"""
    
    @pytest.mark.asyncio
    async def test_classify_disclosure_paid_capital(self):
        """공시 분류 - 유상증자"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        report_name = "주주배정 후 실권주 일반공모 유상증자 결정"
        disclosure_type = client._classify_disclosure(report_name)
        
        assert disclosure_type == DisclosureType.CAPITAL_INCREASE_PAID
    
    @pytest.mark.asyncio
    async def test_classify_disclosure_free_capital(self):
        """공시 분류 - 무상증자"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        report_name = "무상증자 결정"
        disclosure_type = client._classify_disclosure(report_name)
        
        assert disclosure_type == DisclosureType.CAPITAL_INCREASE_FREE
    
    @pytest.mark.asyncio
    async def test_classify_disclosure_dividend(self):
        """공시 분류 - 배당"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        report_name = "현금.현물배당 결정"
        disclosure_type = client._classify_disclosure(report_name)
        
        assert disclosure_type == DisclosureType.CASH_DIVIDEND
    
    @pytest.mark.asyncio
    async def test_classify_disclosure_merger(self):
        """공시 분류 - 합병"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        report_name = "주식의포괄적교환.이전을통한합병등"
        disclosure_type = client._classify_disclosure(report_name)
        
        assert disclosure_type == DisclosureType.MERGER
    
    @pytest.mark.asyncio
    async def test_classify_disclosure_other(self):
        """공시 분류 - 기타"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        report_name = "정기주주총회 소집공고"
        disclosure_type = client._classify_disclosure(report_name)
        
        assert disclosure_type == DisclosureType.OTHER


class TestDARTClientAPI:
    """DART API 통신 테스트"""
    
    @pytest.mark.asyncio
    async def test_fetch_disclosures_success(self):
        """공시 조회 성공"""
        config = DARTConfig(
            api_key="test_key",
            target_disclosure_types=[DisclosureType.CASH_DIVIDEND],
        )
        client = DARTClient(config)
        
        # Mock 응답
        mock_response = {
            "status": "000",
            "message": "정상",
            "list": [
                {
                    "rcept_no": "20240101000001",
                    "corp_code": "00123456",
                    "corp_name": "테스트회사",
                    "stock_code": "005930",
                    "report_nm": "현금배당 결정",
                    "rcept_dt": "20240101",
                    "flr_nm": "테스트회사",
                    "rm": "",
                },
            ],
        }
        
        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value=mock_response)
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(
                client.session,
                "get",
                return_value=mock_cm,
            ):
                disclosures = await client.fetch_disclosures(
                    begin_date="20240101",
                    end_date="20240101",
                )
        
        assert len(disclosures) == 1
        assert disclosures[0].corp_name == "테스트회사"
        assert disclosures[0].disclosure_type == DisclosureType.CASH_DIVIDEND
    
    @pytest.mark.asyncio
    async def test_fetch_disclosures_filtering(self):
        """공시 필터링"""
        config = DARTConfig(
            api_key="test_key",
            target_disclosure_types=[DisclosureType.CASH_DIVIDEND],
        )
        client = DARTClient(config)
        
        # Mock 응답 (배당 1개 + 기타 1개)
        mock_response = {
            "status": "000",
            "message": "정상",
            "list": [
                {
                    "rcept_no": "20240101000001",
                    "corp_code": "00123456",
                    "corp_name": "테스트회사A",
                    "stock_code": "005930",
                    "report_nm": "현금배당 결정",
                    "rcept_dt": "20240101",
                    "flr_nm": "테스트회사A",
                },
                {
                    "rcept_no": "20240101000002",
                    "corp_code": "00123457",
                    "corp_name": "테스트회사B",
                    "stock_code": "000660",
                    "report_nm": "정기주주총회 소집공고",
                    "rcept_dt": "20240101",
                    "flr_nm": "테스트회사B",
                },
            ],
        }
        
        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value=mock_response)
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(
                client.session,
                "get",
                return_value=mock_cm,
            ):
                disclosures = await client.fetch_disclosures(
                    begin_date="20240101",
                    end_date="20240101",
                )
        
        # 배당만 필터링됨
        assert len(disclosures) == 1
        assert disclosures[0].corp_name == "테스트회사A"
    
    @pytest.mark.asyncio
    async def test_fetch_disclosures_api_error(self):
        """API 오류"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        # Mock 오류 응답
        mock_response = {
            "status": "013",
            "message": "OpenAPI 서비스 점검중입니다",
        }
        
        async with client:
            with patch.object(
                client.session,
                "get",
                return_value=AsyncMock(
                    status=200,
                    json=AsyncMock(return_value=mock_response),
                ),
            ):
                disclosures = await client.fetch_disclosures(
                    begin_date="20240101",
                    end_date="20240101",
                )
        
        assert len(disclosures) == 0
        assert client.failed_requests > 0
    
    @pytest.mark.asyncio
    async def test_fetch_disclosures_http_error(self):
        """HTTP 오류"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        async with client:
            with patch.object(
                client.session,
                "get",
                return_value=AsyncMock(status=500),
            ):
                disclosures = await client.fetch_disclosures(
                    begin_date="20240101",
                    end_date="20240101",
                )
        
        assert len(disclosures) == 0
        assert client.failed_requests > 0
    
    @pytest.mark.asyncio
    async def test_statistics_tracking(self):
        """통계 추적"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        mock_response = {
            "status": "000",
            "list": [],
        }
        
        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value=mock_response)
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(
                client.session,
                "get",
                return_value=mock_cm,
            ):
                await client.fetch_disclosures("20240101", "20240101")
                await client.fetch_disclosures("20240102", "20240102")
        
        stats = client.get_statistics()
        
        assert stats["total_requests"] == 2
        assert stats["successful_requests"] == 2
        assert stats["success_rate"] == 100.0


class TestDARTDisclosureCrawler:
    """DART 크롤러 테스트"""
    
    @pytest.mark.asyncio
    async def test_initialization(self):
        """초기화"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config)
        
        assert crawler.is_running is False
        assert crawler.total_checks == 0
        assert len(crawler.seen_disclosures) == 0
    
    @pytest.mark.asyncio
    async def test_check_once(self):
        """단일 체크"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config)
        
        mock_response = {
            "status": "000",
            "list": [
                {
                    "rcept_no": "20240101000001",
                    "corp_code": "00123456",
                    "corp_name": "테스트회사",
                    "stock_code": "005930",
                    "report_nm": "현금배당 결정",
                    "rcept_dt": "20240101",
                    "flr_nm": "테스트회사",
                },
            ],
        }
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[
                DisclosureReport(
                    rcept_no="20240101000001",
                    corp_code="00123456",
                    corp_name="테스트회사",
                    stock_code="005930",
                    report_nm="현금배당 결정",
                    rcept_dt="20240101",
                    flr_nm="테스트회사",
                    disclosure_type=DisclosureType.CASH_DIVIDEND,
                )
            ]),
        ):
            disclosures = await crawler.check_once()
        
        assert len(disclosures) == 1
        assert disclosures[0].corp_name == "테스트회사"
    
    @pytest.mark.asyncio
    async def test_new_disclosure_detection(self):
        """신규 공시 감지"""
        config = DARTConfig(api_key="test_key", check_interval_seconds=1)
        
        callback_results = []
        
        def callback(disclosure: DisclosureReport):
            callback_results.append(disclosure)
        
        crawler = DARTDisclosureCrawler(config, callback=callback)
        
        # Mock 공시 데이터
        mock_disclosures = [
            DisclosureReport(
                rcept_no="20240101000001",
                corp_code="00123456",
                corp_name="테스트회사A",
                stock_code="005930",
                report_nm="현금배당 결정",
                rcept_dt="20240101",
                flr_nm="테스트회사A",
                disclosure_type=DisclosureType.CASH_DIVIDEND,
            ),
        ]
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=mock_disclosures),
        ):
            await crawler._check_new_disclosures()
        
        # 신규 공시 감지
        assert len(callback_results) == 1
        assert callback_results[0].corp_name == "테스트회사A"
        assert crawler.new_disclosures_found == 1
    
    @pytest.mark.asyncio
    async def test_duplicate_disclosure_filtering(self):
        """중복 공시 필터링"""
        config = DARTConfig(api_key="test_key")
        
        callback_results = []
        
        def callback(disclosure: DisclosureReport):
            callback_results.append(disclosure)
        
        crawler = DARTDisclosureCrawler(config, callback=callback)
        
        # 동일한 공시
        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="테스트회사",
            stock_code="005930",
            report_nm="현금배당 결정",
            rcept_dt="20240101",
            flr_nm="테스트회사",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ):
            # 첫 번째 체크
            await crawler._check_new_disclosures()
            
            # 두 번째 체크 (동일 공시)
            await crawler._check_new_disclosures()
        
        # 첫 번째만 콜백 호출
        assert len(callback_results) == 1
        assert crawler.new_disclosures_found == 1
    
    @pytest.mark.asyncio
    async def test_async_callback(self):
        """비동기 콜백"""
        config = DARTConfig(api_key="test_key")
        
        callback_results = []
        
        async def async_callback(disclosure: DisclosureReport):
            await asyncio.sleep(0.01)
            callback_results.append(disclosure)
        
        crawler = DARTDisclosureCrawler(config, callback=async_callback)
        
        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="테스트회사",
            stock_code="005930",
            report_nm="현금배당 결정",
            rcept_dt="20240101",
            flr_nm="테스트회사",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ):
            await crawler._check_new_disclosures()
        
        assert len(callback_results) == 1
    
    @pytest.mark.asyncio
    async def test_crawler_statistics(self):
        """크롤러 통계"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config)
        
        mock_disclosures = [
            DisclosureReport(
                rcept_no=f"2024010100000{i}",
                corp_code="00123456",
                corp_name=f"테스트회사{i}",
                stock_code="005930",
                report_nm="현금배당 결정",
                rcept_dt="20240101",
                flr_nm=f"테스트회사{i}",
                disclosure_type=DisclosureType.CASH_DIVIDEND,
            )
            for i in range(1, 4)
        ]
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=mock_disclosures),
        ):
            await crawler._check_new_disclosures()
            await crawler._check_new_disclosures()
        
        stats = crawler.get_statistics()
        
        assert stats["total_checks"] == 2
        assert stats["total_disclosures_found"] == 6  # 3 * 2
        assert stats["new_disclosures_found"] == 3  # 첫 체크에서만
        assert stats["seen_disclosures_count"] == 3


class TestIntegrationScenarios:
    """통합 시나리오 테스트"""
    
    @pytest.mark.asyncio
    async def test_realistic_disclosure_crawling(self):
        """실제 공시 크롤링 시뮬레이션"""
        config = DARTConfig(
            api_key="test_key",
            check_interval_seconds=1,
            target_disclosure_types=[
                DisclosureType.CAPITAL_INCREASE_PAID,
                DisclosureType.CASH_DIVIDEND,
            ],
        )
        
        detected_disclosures = []
        
        async def callback(disclosure: DisclosureReport):
            detected_disclosures.append(disclosure)
        
        crawler = DARTDisclosureCrawler(config, callback=callback)
        
        # Day 1: 유상증자 1건
        day1_disclosures = [
            DisclosureReport(
                rcept_no="20240101000001",
                corp_code="00123456",
                corp_name="삼성전자",
                stock_code="005930",
                report_nm="유상증자 결정",
                rcept_dt="20240101",
                flr_nm="삼성전자",
                disclosure_type=DisclosureType.CAPITAL_INCREASE_PAID,
            ),
        ]
        
        # Day 2: 배당 2건 (1건은 중복)
        day2_disclosures = [
            day1_disclosures[0],  # 중복
            DisclosureReport(
                rcept_no="20240102000001",
                corp_code="00123457",
                corp_name="SK하이닉스",
                stock_code="000660",
                report_nm="현금배당 결정",
                rcept_dt="20240102",
                flr_nm="SK하이닉스",
                disclosure_type=DisclosureType.CASH_DIVIDEND,
            ),
        ]
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(side_effect=[day1_disclosures, day2_disclosures]),
        ):
            # Day 1 체크
            await crawler._check_new_disclosures()
            
            # Day 2 체크
            await crawler._check_new_disclosures()
        
        # 총 2개 신규 공시 (중복 제외)
        assert len(detected_disclosures) == 2
        assert detected_disclosures[0].corp_name == "삼성전자"
        assert detected_disclosures[1].corp_name == "SK하이닉스"
    
    @pytest.mark.asyncio
    async def test_multiple_disclosure_types(self):
        """다양한 공시 유형 처리"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config)
        
        mock_disclosures = [
            DisclosureReport(
                rcept_no="20240101000001",
                corp_code="00123456",
                corp_name="회사A",
                stock_code="005930",
                report_nm="유상증자 결정",
                rcept_dt="20240101",
                flr_nm="회사A",
                disclosure_type=DisclosureType.CAPITAL_INCREASE_PAID,
            ),
            DisclosureReport(
                rcept_no="20240101000002",
                corp_code="00123457",
                corp_name="회사B",
                stock_code="000660",
                report_nm="무상증자 결정",
                rcept_dt="20240101",
                flr_nm="회사B",
                disclosure_type=DisclosureType.CAPITAL_INCREASE_FREE,
            ),
            DisclosureReport(
                rcept_no="20240101000003",
                corp_code="00123458",
                corp_name="회사C",
                stock_code="035720",
                report_nm="현금배당 결정",
                rcept_dt="20240101",
                flr_nm="회사C",
                disclosure_type=DisclosureType.CASH_DIVIDEND,
            ),
        ]
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=mock_disclosures),
        ):
            disclosures = await crawler.check_once()
        
        # 모든 유형 수집
        assert len(disclosures) == 3
        types = {d.disclosure_type for d in disclosures}
        assert DisclosureType.CAPITAL_INCREASE_PAID in types
        assert DisclosureType.CAPITAL_INCREASE_FREE in types
        assert DisclosureType.CASH_DIVIDEND in types


class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    @pytest.mark.asyncio
    async def test_empty_response(self):
        """빈 응답"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)
        
        mock_response = {
            "status": "000",
            "list": [],
        }
        
        async with client:
            with patch.object(
                client.session,
                "get",
                return_value=AsyncMock(
                    status=200,
                    json=AsyncMock(return_value=mock_response),
                ),
            ):
                disclosures = await client.fetch_disclosures(
                    begin_date="20240101",
                    end_date="20240101",
                )
        
        assert len(disclosures) == 0
    
    @pytest.mark.asyncio
    async def test_callback_exception_handling(self):
        """콜백 예외 처리"""
        config = DARTConfig(api_key="test_key")
        
        def failing_callback(disclosure: DisclosureReport):
            raise ValueError("Callback error")
        
        crawler = DARTDisclosureCrawler(config, callback=failing_callback)
        
        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="테스트회사",
            stock_code="005930",
            report_nm="현금배당 결정",
            rcept_dt="20240101",
            flr_nm="테스트회사",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ):
            # 예외가 발생해도 크롤러는 계속 동작
            await crawler._check_new_disclosures()
        
        assert crawler.new_disclosures_found == 1
    
    @pytest.mark.asyncio
    async def test_no_callback(self):
        """콜백 없음"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config, callback=None)
        
        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="테스트회사",
            stock_code="005930",
            report_nm="현금배당 결정",
            rcept_dt="20240101",
            flr_nm="테스트회사",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )
        
        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ):
            # 콜백 없어도 정상 동작
            await crawler._check_new_disclosures()
        
        assert crawler.new_disclosures_found == 1


class TestFactory:
    """팩토리 함수 테스트"""
    
    def test_create_dart_crawler(self):
        """팩토리 함수로 생성"""
        crawler = create_dart_crawler(
            api_key="test_key",
            check_interval_seconds=60,
            target_types=[DisclosureType.CASH_DIVIDEND],
        )
        
        assert crawler.config.api_key == "test_key"
        assert crawler.config.check_interval_seconds == 60
        assert len(crawler.config.target_disclosure_types) == 1
    
    def test_factory_defaults(self):
        """팩토리 기본값"""
        crawler = create_dart_crawler(api_key="test_key")
        
        assert crawler.config.check_interval_seconds == 300
        assert crawler.config.target_disclosure_types is not None

    def test_factory_with_fetch_details(self):
        """팩토리 fetch_details 옵션"""
        crawler = create_dart_crawler(api_key="test_key", fetch_details=True)
        assert crawler.fetch_details is True

        crawler2 = create_dart_crawler(api_key="test_key")
        assert crawler2.fetch_details is False


class TestDisclosureDetail:
    """DisclosureDetail 데이터클래스 테스트"""

    def test_basic_creation(self):
        """기본 생성"""
        detail = DisclosureDetail(
            rcept_no="20240101000001",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
            raw_content="raw data",
        )
        assert detail.rcept_no == "20240101000001"
        assert detail.disclosure_type == DisclosureType.CASH_DIVIDEND
        assert detail.raw_content == "raw data"
        assert detail.parsed_at is not None

    def test_capital_increase_fields(self):
        """유상증자 필드"""
        detail = DisclosureDetail(
            rcept_no="20240101000001",
            disclosure_type=DisclosureType.CAPITAL_INCREASE_PAID,
            raw_content="data",
            new_shares_count=1_000_000,
            issue_price=50_000,
            capital_increase_amount=50_000_000_000,
            board_decision_date="2024-01-15",
        )
        assert detail.new_shares_count == 1_000_000
        assert detail.issue_price == 50_000
        assert detail.capital_increase_amount == 50_000_000_000

    def test_dividend_fields(self):
        """배당 필드"""
        detail = DisclosureDetail(
            rcept_no="20240101000001",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
            raw_content="data",
            dividend_per_share=1_500,
            dividend_yield=2.5,
            dividend_record_date="2024-12-31",
        )
        assert detail.dividend_per_share == 1_500
        assert detail.dividend_yield == 2.5
        assert detail.dividend_record_date == "2024-12-31"


class TestDARTClientDetail:
    """DARTClient 상세 정보 조회 테스트"""

    @pytest.mark.asyncio
    async def test_fetch_typed_detail_capital_increase(self):
        """유상증자 전용 API 상세 조회"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        mock_response = {
            "status": "000",
            "list": [{
                "corp_name": "삼성전자",
                "stock_code": "005930",
                "nstk_ostk_cnt": "1,000,000",
                "slprc": "50,000",
                "bddd": "20240115",
            }],
        }

        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value=mock_response)
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(client.session, "get", return_value=mock_cm):
                detail = await client.fetch_disclosure_detail(
                    "20240101000001",
                    disclosure_type=DisclosureType.CAPITAL_INCREASE_PAID,
                )

        assert detail is not None
        assert detail.disclosure_type == DisclosureType.CAPITAL_INCREASE_PAID
        assert detail.new_shares_count == 1_000_000
        assert detail.issue_price == 50_000
        assert detail.capital_increase_amount == 50_000_000_000
        assert detail.board_decision_date == "2024-01-15"

    @pytest.mark.asyncio
    async def test_fetch_typed_detail_dividend(self):
        """배당 전용 API 상세 조회"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        mock_response = {
            "status": "000",
            "list": [{
                "corp_name": "SK하이닉스",
                "stock_code": "000660",
                "stk_dvi": "1,500",
                "dvi_rt": "2.5",
                "stk_std_dt": "20241231",
            }],
        }

        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value=mock_response)
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(client.session, "get", return_value=mock_cm):
                detail = await client.fetch_disclosure_detail(
                    "20240101000002",
                    disclosure_type=DisclosureType.CASH_DIVIDEND,
                )

        assert detail is not None
        assert detail.dividend_per_share == 1_500
        assert detail.dividend_yield == 2.5
        assert detail.dividend_record_date == "2024-12-31"

    @pytest.mark.asyncio
    async def test_fetch_typed_detail_free_capital_increase(self):
        """무상증자 전용 API 상세 조회"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        mock_response = {
            "status": "000",
            "list": [{
                "corp_name": "테스트회사",
                "stock_code": "035720",
                "fris_rto": "1:0.5",
                "nstk_ostk_cnt": "500,000",
                "bddd": "20240220",
            }],
        }

        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value=mock_response)
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(client.session, "get", return_value=mock_cm):
                detail = await client.fetch_disclosure_detail(
                    "20240101000003",
                    disclosure_type=DisclosureType.CAPITAL_INCREASE_FREE,
                )

        assert detail is not None
        assert detail.free_issue_ratio == "1:0.5"
        assert detail.new_shares_count == 500_000
        assert detail.board_decision_date == "2024-02-20"

    @pytest.mark.asyncio
    async def test_fetch_detail_fallback_to_document_xml(self):
        """전용 API 없는 유형은 document.xml으로 fallback"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.text = AsyncMock(return_value="<xml>document content</xml>")
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(client.session, "get", return_value=mock_cm):
                detail = await client.fetch_disclosure_detail(
                    "20240101000004",
                    disclosure_type=DisclosureType.MERGER,
                )

        assert detail is not None
        assert detail.disclosure_type == DisclosureType.MERGER
        assert "<xml>document content</xml>" in detail.raw_content

    @pytest.mark.asyncio
    async def test_fetch_detail_no_type_uses_document_xml(self):
        """disclosure_type 미지정 시 document.xml fallback"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 200
            mock_resp.text = AsyncMock(return_value="<doc/>")
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(client.session, "get", return_value=mock_cm):
                detail = await client.fetch_disclosure_detail("20240101000005")

        assert detail is not None
        assert detail.disclosure_type == DisclosureType.OTHER

    @pytest.mark.asyncio
    async def test_fetch_typed_detail_api_error_falls_back(self):
        """전용 API 오류 시 document.xml로 fallback"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        error_response = {"status": "013", "message": "서비스 점검중"}

        call_count = 0

        def mock_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            mock_resp = AsyncMock()
            if call_count == 1:
                # typed API fails
                mock_resp.status = 200
                mock_resp.json = AsyncMock(return_value=error_response)
            else:
                # document.xml succeeds
                mock_resp.status = 200
                mock_resp.text = AsyncMock(return_value="<fallback/>")
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            return mock_cm

        async with client:
            with patch.object(client.session, "get", side_effect=mock_get):
                detail = await client.fetch_disclosure_detail(
                    "20240101000006",
                    disclosure_type=DisclosureType.CAPITAL_INCREASE_PAID,
                )

        assert detail is not None
        assert "<fallback/>" in detail.raw_content
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_fetch_detail_http_error(self):
        """HTTP 오류 시 None 반환"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        async with client:
            mock_resp = AsyncMock()
            mock_resp.status = 500
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            with patch.object(client.session, "get", return_value=mock_cm):
                detail = await client.fetch_disclosure_detail(
                    "20240101000007",
                    disclosure_type=DisclosureType.MERGER,
                )

        assert detail is None
        assert client.failed_requests > 0

    @pytest.mark.asyncio
    async def test_safe_int_parsing(self):
        """_safe_int 유틸리티"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        assert client._safe_int("1,000,000") == 1_000_000
        assert client._safe_int("50000") == 50_000
        assert client._safe_int(None) is None
        assert client._safe_int("invalid") is None
        assert client._safe_int("  123  ") == 123

    @pytest.mark.asyncio
    async def test_safe_float_parsing(self):
        """_safe_float 유틸리티"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        assert client._safe_float("2.5") == 2.5
        assert client._safe_float("1,234.56") == 1234.56
        assert client._safe_float(None) is None
        assert client._safe_float("abc") is None

    @pytest.mark.asyncio
    async def test_format_date(self):
        """_format_date 유틸리티"""
        config = DARTConfig(api_key="test_key")
        client = DARTClient(config)

        assert client._format_date("20240115") == "2024-01-15"
        assert client._format_date("2024-01-15") == "2024-01-15"
        assert client._format_date(None) is None
        assert client._format_date("short") == "short"


class TestCrawlerAutoFetchDetails:
    """크롤러 자동 상세 수집 테스트"""

    @pytest.mark.asyncio
    async def test_auto_fetch_details_on_new_disclosure(self):
        """fetch_details=True 시 신규 공시에 상세 정보 첨부"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config, fetch_details=True)

        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="삼성전자",
            stock_code="005930",
            report_nm="현금배당 결정",
            rcept_dt="20240101",
            flr_nm="삼성전자",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )

        mock_detail = DisclosureDetail(
            rcept_no="20240101000001",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
            raw_content="detail data",
            dividend_per_share=1500,
        )

        mock_fetch_detail = AsyncMock(return_value=mock_detail)

        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ), patch.object(
            crawler.client,
            "fetch_disclosure_detail",
            mock_fetch_detail,
        ):
            await crawler._check_new_disclosures()

        assert crawler.new_disclosures_found == 1
        mock_fetch_detail.assert_called_once_with(
            rcept_no="20240101000001",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )

    @pytest.mark.asyncio
    async def test_no_auto_fetch_when_disabled(self):
        """fetch_details=False 시 상세 수집 안 함"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config, fetch_details=False)

        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="테스트회사",
            stock_code="005930",
            report_nm="현금배당 결정",
            rcept_dt="20240101",
            flr_nm="테스트회사",
            disclosure_type=DisclosureType.CASH_DIVIDEND,
        )

        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ), patch.object(
            crawler.client,
            "fetch_disclosure_detail",
            new=AsyncMock(),
        ) as mock_detail:
            await crawler._check_new_disclosures()

        mock_detail.assert_not_called()

    @pytest.mark.asyncio
    async def test_detail_fetch_error_does_not_crash(self):
        """상세 수집 실패해도 크롤러 계속 동작"""
        config = DARTConfig(api_key="test_key")
        crawler = DARTDisclosureCrawler(config, fetch_details=True)

        mock_disclosure = DisclosureReport(
            rcept_no="20240101000001",
            corp_code="00123456",
            corp_name="테스트회사",
            stock_code="005930",
            report_nm="유상증자 결정",
            rcept_dt="20240101",
            flr_nm="테스트회사",
            disclosure_type=DisclosureType.CAPITAL_INCREASE_PAID,
        )

        with patch.object(
            crawler.client,
            "fetch_disclosures",
            new=AsyncMock(return_value=[mock_disclosure]),
        ), patch.object(
            crawler.client,
            "fetch_disclosure_detail",
            new=AsyncMock(side_effect=Exception("Network error")),
        ):
            # 예외 발생해도 크래시 없이 계속
            await crawler._check_new_disclosures()

        assert crawler.new_disclosures_found == 1
