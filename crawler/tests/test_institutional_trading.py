"""
Institutional Trading Data Crawler Tests

기관 거래 데이터 크롤러의 포괄적인 테스트:
1. 투자자 유형 (기관, 외국인, 개인)
2. 순매수/순매도 계산
3. 기관 거래 요약
4. 시장 지배력 계산
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from crawler.app.collectors.institutional_trading import (
    InstitutionalTradingCrawler,
    InstitutionalConfig,
    InstitutionalTrade,
    InstitutionalSummary,
    InvestorType,
    TradingAction,
    NaverInstitutionalCrawler,
    create_institutional_crawler,
)


class TestInvestorType:
    """투자자 유형 테스트"""
    
    def test_investor_types(self):
        """투자자 유형 정의"""
        assert InvestorType.INSTITUTION.value == "institution"
        assert InvestorType.FOREIGN.value == "foreign"
        assert InvestorType.INDIVIDUAL.value == "individual"


class TestTradingAction:
    """거래 행동 테스트"""
    
    def test_trading_actions(self):
        """거래 행동 정의"""
        assert TradingAction.NET_BUY.value == "net_buy"
        assert TradingAction.NET_SELL.value == "net_sell"
        assert TradingAction.NEUTRAL.value == "neutral"


class TestInstitutionalTrade:
    """기관 거래 데이터 테스트"""
    
    def test_initialization(self):
        """초기화"""
        trade = InstitutionalTrade(
            symbol="005930",
            stock_name="삼성전자",
            investor_type=InvestorType.INSTITUTION,
            buy_amount=1000.0,
            sell_amount=800.0,
            net_amount=200.0,
        )
        
        assert trade.symbol == "005930"
        assert trade.investor_type == InvestorType.INSTITUTION
        assert trade.net_amount == 200.0
    
    def test_net_buy_action(self):
        """순매수 행동"""
        trade = InstitutionalTrade(
            symbol="005930",
            stock_name="삼성전자",
            investor_type=InvestorType.INSTITUTION,
            buy_amount=1000.0,
            sell_amount=800.0,
            net_amount=200.0,
        )
        
        assert trade.action == TradingAction.NET_BUY
    
    def test_net_sell_action(self):
        """순매도 행동"""
        trade = InstitutionalTrade(
            symbol="005930",
            stock_name="삼성전자",
            investor_type=InvestorType.FOREIGN,
            buy_amount=500.0,
            sell_amount=800.0,
            net_amount=-300.0,
        )
        
        assert trade.action == TradingAction.NET_SELL
    
    def test_neutral_action(self):
        """중립 행동"""
        trade = InstitutionalTrade(
            symbol="005930",
            stock_name="삼성전자",
            investor_type=InvestorType.INDIVIDUAL,
            buy_amount=1000.0,
            sell_amount=1000.0,
            net_amount=0.0,
        )
        
        assert trade.action == TradingAction.NEUTRAL
    
    def test_net_volume_calculation(self):
        """순거래량 자동 계산"""
        trade = InstitutionalTrade(
            symbol="005930",
            stock_name="삼성전자",
            investor_type=InvestorType.INSTITUTION,
            buy_amount=1000.0,
            sell_amount=800.0,
            net_amount=200.0,
            buy_volume=10000,
            sell_volume=8000,
        )
        
        assert trade.net_volume == 2000  # 10000 - 8000


class TestInstitutionalSummary:
    """기관 거래 요약 테스트"""
    
    def test_initialization(self):
        """초기화"""
        summary = InstitutionalSummary(
            symbol="005930",
            stock_name="삼성전자",
            institution_net=500.0,
            foreign_net=300.0,
            individual_net=-800.0,
            total_institutional_net=800.0,
            institutional_dominance=75.0,
        )
        
        assert summary.symbol == "005930"
        assert summary.institution_net == 500.0
        assert summary.foreign_net == 300.0
        assert summary.total_institutional_net == 800.0
    
    def test_institutional_dominance(self):
        """시장 지배력"""
        summary = InstitutionalSummary(
            symbol="005930",
            stock_name="삼성전자",
            institution_net=600.0,
            foreign_net=400.0,
            individual_net=-1000.0,
            total_institutional_net=1000.0,
            institutional_dominance=50.0,  # 1000 / 2000 * 100
        )
        
        assert summary.institutional_dominance == 50.0


class TestInstitutionalConfig:
    """설정 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = InstitutionalConfig(
            target_symbols=["005930", "000660"],
        )
        
        assert len(config.target_symbols) == 2
        assert config.check_interval_seconds == 60
    
    def test_default_investor_types(self):
        """기본 투자자 유형"""
        config = InstitutionalConfig()
        
        assert InvestorType.INSTITUTION in config.target_investor_types
        assert InvestorType.FOREIGN in config.target_investor_types
    
    def test_custom_investor_types(self):
        """커스텀 투자자 유형"""
        config = InstitutionalConfig(
            target_investor_types=[
                InvestorType.INSTITUTION,
                InvestorType.FOREIGN,
                InvestorType.INDIVIDUAL,
            ],
        )
        
        assert len(config.target_investor_types) == 3


class TestNaverInstitutionalCrawler:
    """네이버 기관 크롤러 테스트"""
    
    @pytest.mark.asyncio
    async def test_parse_amount_positive(self):
        """금액 파싱 - 양수"""
        config = InstitutionalConfig()
        session = AsyncMock()
        crawler = NaverInstitutionalCrawler(session, config)
        
        amount = crawler._parse_amount("+1,234")
        
        assert amount == 1234.0
    
    @pytest.mark.asyncio
    async def test_parse_amount_negative(self):
        """금액 파싱 - 음수"""
        config = InstitutionalConfig()
        session = AsyncMock()
        crawler = NaverInstitutionalCrawler(session, config)
        
        amount = crawler._parse_amount("-5,678")
        
        assert amount == -5678.0
    
    @pytest.mark.asyncio
    async def test_parse_amount_zero(self):
        """금액 파싱 - 0"""
        config = InstitutionalConfig()
        session = AsyncMock()
        crawler = NaverInstitutionalCrawler(session, config)
        
        amount = crawler._parse_amount("0")
        
        assert amount == 0.0
    
    @pytest.mark.asyncio
    async def test_parse_amount_invalid(self):
        """금액 파싱 - 유효하지 않음"""
        config = InstitutionalConfig()
        session = AsyncMock()
        crawler = NaverInstitutionalCrawler(session, config)
        
        amount = crawler._parse_amount("-")
        
        assert amount == 0.0


class TestInstitutionalTradingCrawler:
    """기관 거래 크롤러 테스트"""
    
    @pytest.mark.asyncio
    async def test_initialization(self):
        """초기화"""
        config = InstitutionalConfig(
            target_symbols=["005930"],
        )
        crawler = InstitutionalTradingCrawler(config)
        
        assert crawler.is_running is False
        assert crawler.total_checks == 0
        assert len(crawler.latest_trades) == 0
    
    @pytest.mark.asyncio
    async def test_stock_name_mapping(self):
        """종목명 매핑"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        name = crawler._get_stock_name("005930")
        
        assert name == "삼성전자"
    
    @pytest.mark.asyncio
    async def test_get_latest_trades(self):
        """최신 거래 조회"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        # 데이터 설정
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=1000.0,
                sell_amount=800.0,
                net_amount=200.0,
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        
        # 조회
        latest = crawler.get_latest_trades("005930")
        
        assert len(latest) == 1
        assert latest[0].net_amount == 200.0
    
    @pytest.mark.asyncio
    async def test_get_summary(self):
        """요약 정보"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        # 데이터 설정
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=1000.0,
                sell_amount=600.0,
                net_amount=400.0,
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.FOREIGN,
                buy_amount=800.0,
                sell_amount=500.0,
                net_amount=300.0,
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INDIVIDUAL,
                buy_amount=500.0,
                sell_amount=1200.0,
                net_amount=-700.0,
                trading_date="20240206",
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        
        # 요약 조회
        summary = crawler.get_summary("005930")
        
        assert summary is not None
        assert summary.institution_net == 400.0
        assert summary.foreign_net == 300.0
        assert summary.individual_net == -700.0
        assert summary.total_institutional_net == 700.0  # 400 + 300
    
    @pytest.mark.asyncio
    async def test_institutional_dominance_calculation(self):
        """시장 지배력 계산"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        # 기관+외국인 순매수 800, 개인 순매도 -800 (총 1600)
        # 지배력 = 800 / 1600 * 100 = 50%
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=1000.0,
                sell_amount=500.0,
                net_amount=500.0,
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.FOREIGN,
                buy_amount=600.0,
                sell_amount=300.0,
                net_amount=300.0,
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INDIVIDUAL,
                buy_amount=300.0,
                sell_amount=1100.0,
                net_amount=-800.0,
                trading_date="20240206",
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        summary = crawler.get_summary("005930")
        
        # 800 / 1600 * 100 = 50%
        assert abs(summary.institutional_dominance - 50.0) < 0.1
    
    @pytest.mark.asyncio
    async def test_statistics(self):
        """통계"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        # 데이터 설정
        crawler.latest_trades["005930"] = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=1000.0,
                sell_amount=800.0,
                net_amount=200.0,
            ),
        ]
        
        stats = crawler.get_statistics()
        
        assert "005930" in stats["cached_symbols"]
        assert stats["is_running"] is False


class TestIntegrationScenarios:
    """통합 시나리오 테스트"""
    
    @pytest.mark.asyncio
    async def test_institutional_net_buy(self):
        """기관 순매수"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        # 기관 + 외국인 모두 순매수
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=2000.0,
                sell_amount=1500.0,
                net_amount=500.0,
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.FOREIGN,
                buy_amount=1500.0,
                sell_amount=1000.0,
                net_amount=500.0,
                trading_date="20240206",
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        summary = crawler.get_summary("005930")
        
        # 기관 + 외국인 총 순매수 1000
        assert summary.total_institutional_net == 1000.0
        assert summary.total_institutional_net > 0  # 순매수
    
    @pytest.mark.asyncio
    async def test_institutional_net_sell(self):
        """기관 순매도"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        # 기관 + 외국인 모두 순매도
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=1000.0,
                sell_amount=1500.0,
                net_amount=-500.0,
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.FOREIGN,
                buy_amount=800.0,
                sell_amount=1200.0,
                net_amount=-400.0,
                trading_date="20240206",
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        summary = crawler.get_summary("005930")
        
        # 기관 + 외국인 총 순매도 -900
        assert summary.total_institutional_net == -900.0
        assert summary.total_institutional_net < 0  # 순매도
    
    @pytest.mark.asyncio
    async def test_mixed_trading(self):
        """혼합 거래 (기관 매수, 외국인 매도)"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=2000.0,
                sell_amount=1000.0,
                net_amount=1000.0,  # 순매수
                trading_date="20240206",
            ),
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.FOREIGN,
                buy_amount=500.0,
                sell_amount=1200.0,
                net_amount=-700.0,  # 순매도
                trading_date="20240206",
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        summary = crawler.get_summary("005930")
        
        # 기관 1000 - 외국인 700 = 300 순매수
        assert summary.total_institutional_net == 300.0


class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    @pytest.mark.asyncio
    async def test_empty_trades(self):
        """빈 거래 데이터"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        summary = crawler.get_summary("005930")
        
        assert summary is None
    
    @pytest.mark.asyncio
    async def test_zero_net_amount(self):
        """순매수 0"""
        config = InstitutionalConfig(target_symbols=["005930"])
        crawler = InstitutionalTradingCrawler(config)
        
        trades = [
            InstitutionalTrade(
                symbol="005930",
                stock_name="삼성전자",
                investor_type=InvestorType.INSTITUTION,
                buy_amount=1000.0,
                sell_amount=1000.0,
                net_amount=0.0,
                trading_date="20240206",
            ),
        ]
        
        crawler.latest_trades["005930"] = trades
        summary = crawler.get_summary("005930")
        
        assert summary.institution_net == 0.0
        assert summary.total_institutional_net == 0.0


class TestFactory:
    """팩토리 함수 테스트"""
    
    def test_create_institutional_crawler(self):
        """팩토리 함수로 생성"""
        crawler = create_institutional_crawler(
            target_symbols=["005930", "000660"],
            check_interval_seconds=30,
            target_investor_types=[InvestorType.INSTITUTION],
        )
        
        assert len(crawler.config.target_symbols) == 2
        assert crawler.config.check_interval_seconds == 30
        assert len(crawler.config.target_investor_types) == 1
    
    def test_factory_defaults(self):
        """팩토리 기본값"""
        crawler = create_institutional_crawler(
            target_symbols=["005930"],
        )
        
        assert crawler.config.check_interval_seconds == 60
        assert InvestorType.INSTITUTION in crawler.config.target_investor_types
        assert InvestorType.FOREIGN in crawler.config.target_investor_types
