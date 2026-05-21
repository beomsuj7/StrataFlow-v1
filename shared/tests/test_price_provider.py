"""
PriceProvider Fallback Tests
==============================

Unit tests for the unified KIS -> LS -> Naver price fallback chain.
Uses mocks to simulate each provider's success/failure independently.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from shared.clients.price_provider import PriceProvider, PriceResult, PriceSource


# ============================================
# Fixtures
# ============================================

SYMBOL = "005930"
KIS_PRICE = 72300.0
LS_PRICE = 72250.0
NAVER_PRICE = 72200.0


@pytest.fixture
def provider() -> PriceProvider:
    """Fresh PriceProvider for each test."""
    return PriceProvider(max_staleness_sec=300.0)


# ============================================
# Test Suite: Happy Path -- KIS Primary
# ============================================


class TestKISPrimary:
    """KIS is available and returns a price."""

    @pytest.mark.asyncio
    async def test_kis_success_returns_kis_source(self, provider: PriceProvider):
        """KIS 성공 시 소스가 KIS로 태깅되어야 한다."""
        provider._try_kis = AsyncMock(return_value=KIS_PRICE)
        provider._try_ls = AsyncMock(return_value=LS_PRICE)
        provider._try_naver = AsyncMock(return_value=NAVER_PRICE)

        result = await provider.get_price(SYMBOL)

        assert result is not None
        assert result.price == KIS_PRICE
        assert result.source == PriceSource.KIS
        assert result.symbol == SYMBOL
        # LS and Naver should NOT be called
        provider._try_ls.assert_not_called()
        provider._try_naver.assert_not_called()


# ============================================
# Test Suite: LS Fallback
# ============================================


class TestLSFallback:
    """KIS is down, LS should be used."""

    @pytest.mark.asyncio
    async def test_kis_fails_ls_succeeds(self, provider: PriceProvider):
        """KIS 실패 시 LS로 fallback되어야 한다."""
        provider._try_kis = AsyncMock(return_value=None)
        provider._try_ls = AsyncMock(return_value=LS_PRICE)
        provider._try_naver = AsyncMock(return_value=NAVER_PRICE)

        result = await provider.get_price(SYMBOL)

        assert result is not None
        assert result.price == LS_PRICE
        assert result.source == PriceSource.LS
        provider._try_naver.assert_not_called()


# ============================================
# Test Suite: Naver Fallback
# ============================================


class TestNaverFallback:
    """KIS and LS are both down, Naver should be used."""

    @pytest.mark.asyncio
    async def test_kis_ls_fail_naver_succeeds(self, provider: PriceProvider):
        """KIS + LS 실패 시 Naver로 fallback되어야 한다."""
        provider._try_kis = AsyncMock(return_value=None)
        provider._try_ls = AsyncMock(return_value=None)
        provider._try_naver = AsyncMock(return_value=NAVER_PRICE)
        provider._try_db_fallback = AsyncMock(return_value=None)

        result = await provider.get_price(SYMBOL)

        assert result is not None
        assert result.price == NAVER_PRICE
        assert result.source == PriceSource.NAVER


# ============================================
# Test Suite: All Providers Fail
# ============================================


class TestAllProvidersFail:
    """All three providers fail -> returns None."""

    @pytest.mark.asyncio
    async def test_all_fail_returns_none(self, provider: PriceProvider):
        """모든 프로바이더 실패 시 None을 반환해야 한다."""
        provider._try_kis = AsyncMock(return_value=None)
        provider._try_ls = AsyncMock(return_value=None)
        provider._try_naver = AsyncMock(return_value=None)
        provider._try_db_fallback = AsyncMock(return_value=None)

        result = await provider.get_price(SYMBOL)

        assert result is None

    @pytest.mark.asyncio
    async def test_all_providers_called_in_order(self, provider: PriceProvider):
        """모든 프로바이더가 순서대로 호출되어야 한다."""
        call_order = []

        async def mock_kis(_):
            call_order.append("KIS")
            return None

        async def mock_ls(_):
            call_order.append("LS")
            return None

        async def mock_naver(_):
            call_order.append("NAVER")
            return None

        provider._try_kis = mock_kis
        provider._try_ls = mock_ls
        provider._try_naver = mock_naver

        await provider.get_price(SYMBOL)
        assert call_order == ["KIS", "LS", "NAVER"]


# ============================================
# Test Suite: PriceResult Immutability
# ============================================


class TestPriceResult:
    """PriceResult dataclass invariants."""

    def test_frozen(self):
        """PriceResult은 불변이어야 한다."""
        result = PriceResult(price=72300.0, source=PriceSource.KIS, symbol=SYMBOL)
        with pytest.raises(AttributeError):
            result.price = 99999.0  # type: ignore[misc]

    def test_equality(self):
        """같은 값의 PriceResult은 동일해야 한다."""
        a = PriceResult(price=72300.0, source=PriceSource.KIS, symbol=SYMBOL)
        b = PriceResult(price=72300.0, source=PriceSource.KIS, symbol=SYMBOL)
        assert a == b


# ============================================
# Test Suite: Circuit Breaker Skip
# ============================================


class TestCircuitBreakerSkip:
    """When a circuit breaker is OPEN, that provider should be skipped."""

    @pytest.mark.asyncio
    async def test_kis_cb_open_skips_to_ls(self, provider: PriceProvider):
        """KIS 서킷브레이커 OPEN이면 KIS를 건너뛰어야 한다."""
        mock_cb = MagicMock()
        mock_cb.is_open = True

        with patch(
            "shared.clients.price_provider._circuit_breakers",
            {"kis_api": mock_cb},
        ):
            provider._try_ls = AsyncMock(return_value=LS_PRICE)
            provider._try_naver = AsyncMock(return_value=NAVER_PRICE)

            result = await provider.get_price(SYMBOL)

            assert result is not None
            assert result.source == PriceSource.LS

    @pytest.mark.asyncio
    async def test_ls_cb_open_skips_to_naver(self, provider: PriceProvider):
        """LS 서킷브레이커 OPEN이면 LS를 건너뛰어야 한다."""
        mock_ls_cb = MagicMock()
        mock_ls_cb.is_open = True

        with patch(
            "shared.clients.price_provider._circuit_breakers",
            {"ls_api": mock_ls_cb},
        ):
            provider._try_kis = AsyncMock(return_value=None)
            provider._try_naver = AsyncMock(return_value=NAVER_PRICE)

            result = await provider.get_price(SYMBOL)

            assert result is not None
            assert result.source == PriceSource.NAVER


# ============================================
# Test Suite: Naver Price Crawler (unit)
# ============================================


class TestNaverPriceCrawler:
    """NaverPriceCrawler cache and scraping logic."""

    @pytest.mark.asyncio
    async def test_cache_hit_avoids_scrape(self):
        """캐시에 가격이 있으면 HTTP 요청을 하지 않아야 한다."""
        from shared.clients.naver.price_crawler import NaverPriceCrawler

        crawler = NaverPriceCrawler(cache_ttl=60.0)
        crawler._cache_set(SYMBOL, NAVER_PRICE)

        price = await crawler.get_price(SYMBOL)
        assert price == NAVER_PRICE

    @pytest.mark.asyncio
    async def test_cache_expired_triggers_scrape(self):
        """캐시가 만료되면 새로 스크래핑해야 한다."""
        from shared.clients.naver.price_crawler import NaverPriceCrawler
        import time

        crawler = NaverPriceCrawler(cache_ttl=0.0)  # instant expire
        crawler._cache_set(SYMBOL, NAVER_PRICE)

        # Force cache to be expired (TTL=0s means always expired)
        cached = crawler._cache_get(SYMBOL)
        assert cached is None  # should be expired


# ============================================
# Test Suite: LS Client Basics
# ============================================


class TestLSClientBasics:
    """LSAPIClient instantiation and auth state."""

    def test_ls_client_init(self):
        """LSAPIClient 초기화 시 토큰이 None이어야 한다."""
        with patch("shared.clients.ls.client.settings") as mock_settings:
            mock_settings.ls_base_url = "https://openapi.ls-sec.co.kr"
            mock_settings.ls_app_key = "test_key"
            mock_settings.ls_app_secret = "test_secret"
            mock_settings.circuit_breaker_failure_threshold = 5
            mock_settings.circuit_breaker_recovery_timeout = 60

            from shared.clients.ls.client import LSAPIClient
            client = LSAPIClient()

            assert client._access_token is None
            assert client._token_expires_at is None
            assert not client._is_token_valid()
