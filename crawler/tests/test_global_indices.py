"""
Global Indices Crawler Tests

글로벌 지수 크롤러의 포괄적인 테스트:
1. 지수 정의 (NASDAQ, S&P 500, Gold 등)
2. Yahoo Finance API 통신
3. 가격 데이터 파싱
4. 크롤러 동작
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch, Mock

try:
    import yfinance
    HAS_YFINANCE = True
except ImportError:
    HAS_YFINANCE = False

requires_yfinance = pytest.mark.skipif(
    not HAS_YFINANCE,
    reason="yfinance not installed. Install with: pip install yfinance",
)

from crawler.app.collectors.global_indices import (
    GlobalIndexCrawler,
    GlobalIndexConfig,
    YahooFinanceClient,
    IndexType,
    IndexPrice,
    GlobalIndex,
    GLOBAL_INDICES,
    create_global_index_crawler,
)


class TestGlobalIndices:
    """글로벌 지수 정의 테스트"""
    
    def test_indices_defined(self):
        """지수 정의"""
        assert "NQ" in GLOBAL_INDICES  # NASDAQ Futures
        assert "ES" in GLOBAL_INDICES  # S&P 500 Futures
        assert "GC" in GLOBAL_INDICES  # Gold
        assert "BTC" in GLOBAL_INDICES  # Bitcoin
    
    def test_index_properties(self):
        """지수 속성"""
        nq = GLOBAL_INDICES["NQ"]
        
        assert nq.symbol == "NQ"
        assert nq.name == "NASDAQ Futures"
        assert nq.index_type == IndexType.FUTURES
        assert nq.yahoo_symbol == "NQ=F"
    
    def test_index_types(self):
        """지수 유형"""
        assert GLOBAL_INDICES["NQ"].index_type == IndexType.FUTURES
        assert GLOBAL_INDICES["GC"].index_type == IndexType.COMMODITY
        assert GLOBAL_INDICES["DXY"].index_type == IndexType.CURRENCY
        assert GLOBAL_INDICES["BTC"].index_type == IndexType.CRYPTO
        assert GLOBAL_INDICES["SPX"].index_type == IndexType.INDEX


class TestGlobalIndexConfig:
    """설정 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = GlobalIndexConfig()
        
        assert config.check_interval_seconds == 60
        assert config.max_retries == 3
    
    def test_default_symbols(self):
        """기본 심볼"""
        config = GlobalIndexConfig()
        
        # 주요 선물 포함
        assert "NQ" in config.target_symbols
        assert "ES" in config.target_symbols
        assert "YM" in config.target_symbols
        
        # 지수 포함
        assert "SPX" in config.target_symbols
        assert "VIX" in config.target_symbols
        
        # 원자재 포함
        assert "GC" in config.target_symbols
        assert "CL" in config.target_symbols
    
    def test_custom_symbols(self):
        """커스텀 심볼"""
        config = GlobalIndexConfig(
            target_symbols=["NQ", "BTC"],
        )
        
        assert len(config.target_symbols) == 2
        assert "NQ" in config.target_symbols
        assert "BTC" in config.target_symbols


class TestIndexPrice:
    """가격 데이터 테스트"""
    
    def test_initialization(self):
        """초기화"""
        price = IndexPrice(
            symbol="NQ",
            name="NASDAQ Futures",
            index_type=IndexType.FUTURES,
            price=15000.0,
            change=100.0,
            change_percent=0.67,
        )
        
        assert price.symbol == "NQ"
        assert price.price == 15000.0
        assert price.change == 100.0
        assert price.change_percent == 0.67
    
    def test_ohlcv(self):
        """OHLCV 데이터"""
        price = IndexPrice(
            symbol="ES",
            name="S&P 500 Futures",
            index_type=IndexType.FUTURES,
            price=4500.0,
            change=25.0,
            change_percent=0.56,
            open=4475.0,
            high=4510.0,
            low=4470.0,
            volume=1000000,
        )
        
        assert price.open == 4475.0
        assert price.high == 4510.0
        assert price.low == 4470.0
        assert price.volume == 1000000
    
    def test_timestamp_auto_generated(self):
        """타임스탬프 자동 생성"""
        price = IndexPrice(
            symbol="GC",
            name="Gold",
            index_type=IndexType.COMMODITY,
            price=2000.0,
            change=10.0,
            change_percent=0.5,
        )
        
        assert price.timestamp is not None
        assert isinstance(price.timestamp, datetime)


@requires_yfinance
class TestYahooFinanceClient:
    """Yahoo Finance 클라이언트 테스트"""
    
    @pytest.mark.asyncio
    async def test_initialization(self):
        """초기화"""
        client = YahooFinanceClient()
        
        assert client.total_requests == 0
        assert client.successful_requests == 0
    
    @pytest.mark.asyncio
    async def test_fetch_price_success(self):
        """가격 조회 성공"""
        client = YahooFinanceClient()
        
        # Mock yfinance
        mock_ticker = MagicMock()
        mock_ticker.info = {
            "regularMarketPrice": 15000.0,
            "regularMarketPreviousClose": 14900.0,
            "regularMarketOpen": 14950.0,
            "regularMarketDayHigh": 15100.0,
            "regularMarketDayLow": 14900.0,
            "regularMarketVolume": 1000000,
            "marketState": "REGULAR",
        }
        
        with patch("yfinance.Ticker", return_value=mock_ticker):
            price = await client.fetch_price(
                "NQ",
                GLOBAL_INDICES["NQ"],
            )
        
        assert price is not None
        assert price.symbol == "NQ"
        assert price.price == 15000.0
        assert price.change == 100.0  # 15000 - 14900
        assert abs(price.change_percent - 0.671) < 0.01  # (100 / 14900) * 100
    
    @pytest.mark.asyncio
    async def test_fetch_price_calculation(self):
        """변동률 계산"""
        client = YahooFinanceClient()
        
        mock_ticker = MagicMock()
        mock_ticker.info = {
            "regularMarketPrice": 4500.0,
            "regularMarketPreviousClose": 4400.0,
        }
        
        with patch("yfinance.Ticker", return_value=mock_ticker):
            price = await client.fetch_price(
                "ES",
                GLOBAL_INDICES["ES"],
            )
        
        assert price.change == 100.0
        assert abs(price.change_percent - 2.27) < 0.01  # (100 / 4400) * 100
    
    @pytest.mark.asyncio
    async def test_fetch_price_no_data(self):
        """데이터 없음"""
        client = YahooFinanceClient()
        
        mock_ticker = MagicMock()
        mock_ticker.info = {}
        
        with patch("yfinance.Ticker", return_value=mock_ticker):
            price = await client.fetch_price(
                "INVALID",
                GlobalIndex("INVALID", "Invalid", IndexType.INDEX, "US"),
            )
        
        assert price is None
        assert client.failed_requests > 0
    
    @pytest.mark.asyncio
    async def test_statistics_tracking(self):
        """통계 추적"""
        client = YahooFinanceClient()
        
        mock_ticker = MagicMock()
        mock_ticker.info = {
            "regularMarketPrice": 15000.0,
            "regularMarketPreviousClose": 14900.0,
        }
        
        with patch("yfinance.Ticker", return_value=mock_ticker):
            await client.fetch_price("NQ", GLOBAL_INDICES["NQ"])
            await client.fetch_price("ES", GLOBAL_INDICES["ES"])
        
        stats = client.get_statistics()
        
        assert stats["total_requests"] == 2
        assert stats["successful_requests"] == 2
        assert stats["success_rate"] == 100.0


@requires_yfinance
class TestGlobalIndexCrawler:
    """글로벌 지수 크롤러 테스트"""
    
    @pytest.mark.asyncio
    async def test_initialization(self):
        """초기화"""
        config = GlobalIndexConfig(target_symbols=["NQ", "ES"])
        crawler = GlobalIndexCrawler(config)
        
        assert crawler.is_running is False
        assert crawler.total_checks == 0
        assert len(crawler.latest_prices) == 0
    
    @pytest.mark.asyncio
    async def test_fetch_once(self):
        """단일 조회"""
        config = GlobalIndexConfig(target_symbols=["NQ"])
        crawler = GlobalIndexCrawler(config)
        
        # Mock client
        mock_price = IndexPrice(
            symbol="NQ",
            name="NASDAQ Futures",
            index_type=IndexType.FUTURES,
            price=15000.0,
            change=100.0,
            change_percent=0.67,
        )
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=AsyncMock(return_value=mock_price),
        ):
            prices = await crawler.fetch_once()
        
        assert "NQ" in prices
        assert prices["NQ"].price == 15000.0
    
    @pytest.mark.asyncio
    async def test_fetch_multiple_indices(self):
        """다중 지수 조회"""
        config = GlobalIndexConfig(target_symbols=["NQ", "ES", "GC"])
        crawler = GlobalIndexCrawler(config)
        
        # Mock prices
        mock_prices = {
            "NQ": IndexPrice("NQ", "NASDAQ", IndexType.FUTURES, 15000.0, 100.0, 0.67),
            "ES": IndexPrice("ES", "S&P 500", IndexType.FUTURES, 4500.0, 25.0, 0.56),
            "GC": IndexPrice("GC", "Gold", IndexType.COMMODITY, 2000.0, 10.0, 0.5),
        }
        
        async def mock_fetch(symbol, index_info):
            return mock_prices.get(symbol)
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=mock_fetch,
        ):
            prices = await crawler.fetch_once()
        
        assert len(prices) == 3
        assert prices["NQ"].price == 15000.0
        assert prices["ES"].price == 4500.0
        assert prices["GC"].price == 2000.0
    
    @pytest.mark.asyncio
    async def test_callback_invocation(self):
        """콜백 호출"""
        config = GlobalIndexConfig(target_symbols=["NQ"])
        
        callback_results = []
        
        def callback(price: IndexPrice):
            callback_results.append(price)
        
        crawler = GlobalIndexCrawler(config, callback=callback)
        
        mock_price = IndexPrice(
            symbol="NQ",
            name="NASDAQ Futures",
            index_type=IndexType.FUTURES,
            price=15000.0,
            change=100.0,
            change_percent=0.67,
        )
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=AsyncMock(return_value=mock_price),
        ):
            await crawler.fetch_once()
        
        assert len(callback_results) == 1
        assert callback_results[0].symbol == "NQ"
    
    @pytest.mark.asyncio
    async def test_async_callback(self):
        """비동기 콜백"""
        config = GlobalIndexConfig(target_symbols=["NQ"])
        
        callback_results = []
        
        async def async_callback(price: IndexPrice):
            await asyncio.sleep(0.01)
            callback_results.append(price)
        
        crawler = GlobalIndexCrawler(config, callback=async_callback)
        
        mock_price = IndexPrice(
            symbol="NQ",
            name="NASDAQ Futures",
            index_type=IndexType.FUTURES,
            price=15000.0,
            change=100.0,
            change_percent=0.67,
        )
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=AsyncMock(return_value=mock_price),
        ):
            await crawler.fetch_once()
        
        assert len(callback_results) == 1
    
    @pytest.mark.asyncio
    async def test_get_latest_price(self):
        """최신 가격 조회"""
        config = GlobalIndexConfig(target_symbols=["NQ"])
        crawler = GlobalIndexCrawler(config)
        
        mock_price = IndexPrice(
            symbol="NQ",
            name="NASDAQ Futures",
            index_type=IndexType.FUTURES,
            price=15000.0,
            change=100.0,
            change_percent=0.67,
        )
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=AsyncMock(return_value=mock_price),
        ):
            await crawler.fetch_once()
        
        latest = crawler.get_latest_price("NQ")
        
        assert latest is not None
        assert latest.price == 15000.0
    
    @pytest.mark.asyncio
    async def test_statistics(self):
        """통계"""
        config = GlobalIndexConfig(target_symbols=["NQ", "ES"])
        crawler = GlobalIndexCrawler(config)
        
        mock_price = IndexPrice(
            symbol="NQ",
            name="NASDAQ Futures",
            index_type=IndexType.FUTURES,
            price=15000.0,
            change=100.0,
            change_percent=0.67,
        )
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=AsyncMock(return_value=mock_price),
        ):
            await crawler.fetch_once()
            await crawler.fetch_once()
        
        stats = crawler.get_statistics()
        
        assert stats["total_checks"] == 2
        assert stats["total_updates"] >= 2
        assert "NQ" in stats["cached_symbols"]


@requires_yfinance
class TestIntegrationScenarios:
    """통합 시나리오 테스트"""
    
    @pytest.mark.asyncio
    async def test_realistic_market_data(self):
        """실제 시장 데이터 시뮬레이션"""
        config = GlobalIndexConfig(
            target_symbols=["NQ", "ES", "GC", "BTC"],
        )
        
        collected_data = []
        
        def callback(price: IndexPrice):
            collected_data.append(price)
        
        crawler = GlobalIndexCrawler(config, callback=callback)
        
        # Mock 시장 데이터
        mock_prices = {
            "NQ": IndexPrice("NQ", "NASDAQ", IndexType.FUTURES, 15000.0, 150.0, 1.01),
            "ES": IndexPrice("ES", "S&P 500", IndexType.FUTURES, 4500.0, -25.0, -0.55),
            "GC": IndexPrice("GC", "Gold", IndexType.COMMODITY, 2050.0, 30.0, 1.49),
            "BTC": IndexPrice("BTC", "Bitcoin", IndexType.CRYPTO, 65000.0, 2000.0, 3.17),
        }
        
        async def mock_fetch(symbol, index_info):
            return mock_prices.get(symbol)
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=mock_fetch,
        ):
            prices = await crawler.fetch_once()
        
        # 모든 지수 수집
        assert len(prices) == 4
        
        # 상승/하락 확인
        assert prices["NQ"].change > 0  # 상승
        assert prices["ES"].change < 0  # 하락
        assert prices["GC"].change > 0  # 상승
        assert prices["BTC"].change > 0  # 상승
        
        # 콜백 호출 확인
        assert len(collected_data) == 4
    
    @pytest.mark.asyncio
    async def test_market_types_coverage(self):
        """다양한 시장 유형"""
        config = GlobalIndexConfig(
            target_symbols=["NQ", "GC", "DXY", "BTC", "SPX"],
        )
        
        crawler = GlobalIndexCrawler(config)
        
        mock_prices = {
            "NQ": IndexPrice("NQ", "NASDAQ", IndexType.FUTURES, 15000.0, 100.0, 0.67),
            "GC": IndexPrice("GC", "Gold", IndexType.COMMODITY, 2000.0, 10.0, 0.5),
            "DXY": IndexPrice("DXY", "Dollar", IndexType.CURRENCY, 103.5, 0.5, 0.48),
            "BTC": IndexPrice("BTC", "Bitcoin", IndexType.CRYPTO, 65000.0, 1000.0, 1.56),
            "SPX": IndexPrice("SPX", "S&P 500", IndexType.INDEX, 4500.0, 25.0, 0.56),
        }
        
        async def mock_fetch(symbol, index_info):
            return mock_prices.get(symbol)
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=mock_fetch,
        ):
            prices = await crawler.fetch_once()
        
        # 모든 유형 수집
        types = {price.index_type for price in prices.values()}
        
        assert IndexType.FUTURES in types
        assert IndexType.COMMODITY in types
        assert IndexType.CURRENCY in types
        assert IndexType.CRYPTO in types
        assert IndexType.INDEX in types


@requires_yfinance
class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    @pytest.mark.asyncio
    async def test_empty_target_symbols(self):
        """빈 타겟 심볼"""
        config = GlobalIndexConfig(target_symbols=[])
        crawler = GlobalIndexCrawler(config)
        
        prices = await crawler.fetch_once()
        
        assert len(prices) == 0
    
    @pytest.mark.asyncio
    async def test_invalid_symbol(self):
        """유효하지 않은 심볼"""
        config = GlobalIndexConfig(target_symbols=["INVALID"])
        crawler = GlobalIndexCrawler(config)
        
        # 에러 로그만 발생, 크래시 안 함
        prices = await crawler.fetch_once()
        
        assert len(prices) == 0
    
    @pytest.mark.asyncio
    async def test_partial_fetch_failure(self):
        """부분 실패"""
        config = GlobalIndexConfig(target_symbols=["NQ", "ES"])
        crawler = GlobalIndexCrawler(config)
        
        # NQ 성공, ES 실패
        async def mock_fetch(symbol, index_info):
            if symbol == "NQ":
                return IndexPrice("NQ", "NASDAQ", IndexType.FUTURES, 15000.0, 100.0, 0.67)
            return None
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=mock_fetch,
        ):
            prices = await crawler.fetch_once()
        
        # NQ만 수집됨
        assert len(prices) == 1
        assert "NQ" in prices
    
    @pytest.mark.asyncio
    async def test_callback_exception_handling(self):
        """콜백 예외 처리"""
        config = GlobalIndexConfig(target_symbols=["NQ"])
        
        def failing_callback(price: IndexPrice):
            raise ValueError("Callback error")
        
        crawler = GlobalIndexCrawler(config, callback=failing_callback)
        
        mock_price = IndexPrice("NQ", "NASDAQ", IndexType.FUTURES, 15000.0, 100.0, 0.67)
        
        with patch.object(
            crawler.client,
            "fetch_price",
            new=AsyncMock(return_value=mock_price),
        ):
            # 예외 발생해도 크롤러는 정상 동작
            prices = await crawler.fetch_once()
        
        assert "NQ" in prices


@requires_yfinance
class TestFactory:
    """팩토리 함수 테스트"""
    
    def test_create_global_index_crawler(self):
        """팩토리 함수로 생성"""
        crawler = create_global_index_crawler(
            target_symbols=["NQ", "ES"],
            check_interval_seconds=30,
        )
        
        assert len(crawler.config.target_symbols) == 2
        assert crawler.config.check_interval_seconds == 30
    
    def test_factory_defaults(self):
        """팩토리 기본값"""
        crawler = create_global_index_crawler()
        
        assert crawler.config.check_interval_seconds == 60
        assert crawler.config.target_symbols is not None
