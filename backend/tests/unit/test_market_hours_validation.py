"""
Market Hours Validation Tests
Tests market hours checking for Korean Stock Exchange (KRX)
"""

import pytest
from datetime import datetime, time
from app.application.services.market_hours import (
    MarketHoursService,
    MarketPhase,
    get_market_hours_service
)


@pytest.mark.unit
class TestMarketHoursService:
    """Unit tests for MarketHoursService"""
    
    def test_regular_trading_hours_allowed(self):
        """
        Test: Regular trading hours (09:00 - 15:30) should allow trading
        """
        service = MarketHoursService()
        
        # Test various times during regular hours
        test_times = [
            datetime(2026, 2, 10, 9, 0, 0),    # Opening
            datetime(2026, 2, 10, 12, 0, 0),   # Midday
            datetime(2026, 2, 10, 15, 0, 0),   # Before closing auction
            datetime(2026, 2, 10, 15, 25, 0),  # During closing auction
        ]
        
        for test_time in test_times:
            is_allowed, phase, reason = service.is_trading_allowed(test_time)
            assert is_allowed, f"Trading should be allowed at {test_time.time()}: {reason}"
            assert phase in [MarketPhase.REGULAR, MarketPhase.CLOSING_AUCTION]
            print(f"[OK] {test_time.time()}: {phase.value} - {reason}")
    
    def test_pre_market_hours_blocked(self):
        """
        Test: Pre-market hours (08:00 - 09:00) should block trading by default
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 8, 30, 0)  # Pre-market
        is_allowed, phase, reason = service.is_trading_allowed(test_time)
        
        assert not is_allowed, "Trading should be blocked during pre-market"
        assert phase == MarketPhase.PRE_OPEN
        assert "pre-market" in reason.lower()
        print(f"[OK] Pre-market blocked: {reason}")
    
    def test_pre_market_allowed_when_enabled(self):
        """
        Test: Pre-market trading can be enabled with flag
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 8, 30, 0)
        is_allowed, phase, reason = service.is_trading_allowed(
            test_time,
            allow_pre_market=True
        )
        
        assert is_allowed, "Pre-market trading should be allowed when enabled"
        assert phase == MarketPhase.PRE_OPEN
        print(f"[OK] Pre-market allowed: {reason}")
    
    def test_after_hours_blocked(self):
        """
        Test: After-hours (15:30 - 16:00) should block trading by default
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 15, 45, 0)  # After-hours
        is_allowed, phase, reason = service.is_trading_allowed(test_time)
        
        assert not is_allowed, "Trading should be blocked after hours"
        assert phase == MarketPhase.AFTER_HOURS
        assert "after-hours" in reason.lower()
        print(f"[OK] After-hours blocked: {reason}")
    
    def test_after_hours_allowed_when_enabled(self):
        """
        Test: After-hours trading can be enabled with flag
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 15, 45, 0)
        is_allowed, phase, reason = service.is_trading_allowed(
            test_time,
            allow_after_hours=True
        )
        
        assert is_allowed, "After-hours trading should be allowed when enabled"
        assert phase == MarketPhase.AFTER_HOURS
        print(f"[OK] After-hours allowed: {reason}")
    
    def test_market_closed_before_open(self):
        """
        Test: Market closed before 08:00
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 7, 0, 0)  # Before pre-market
        is_allowed, phase, reason = service.is_trading_allowed(test_time)
        
        assert not is_allowed, "Market should be closed before 08:00"
        assert phase == MarketPhase.CLOSED
        assert "09:00" in reason  # Should mention regular open time
        print(f"[OK] Market closed (before open): {reason}")
    
    def test_market_closed_after_hours_end(self):
        """
        Test: Market closed after 16:00
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 17, 0, 0)  # After all trading
        is_allowed, phase, reason = service.is_trading_allowed(test_time)
        
        assert not is_allowed, "Market should be closed after 16:00"
        assert phase == MarketPhase.CLOSED
        assert "15:30" in reason  # Should mention regular close time
        print(f"[OK] Market closed (after hours end): {reason}")
    
    def test_weekend_blocked(self):
        """
        Test: Weekends should be blocked
        """
        service = MarketHoursService()
        
        # Saturday
        saturday = datetime(2026, 2, 14, 12, 0, 0)  # Saturday noon
        is_allowed, phase, reason = service.is_trading_allowed(saturday)
        
        assert not is_allowed, "Trading should be blocked on Saturday"
        assert phase == MarketPhase.WEEKEND
        assert "weekend" in reason.lower()
        print(f"[OK] Saturday blocked: {reason}")
        
        # Sunday
        sunday = datetime(2026, 2, 15, 12, 0, 0)  # Sunday noon
        is_allowed, phase, reason = service.is_trading_allowed(sunday)
        
        assert not is_allowed, "Trading should be blocked on Sunday"
        assert phase == MarketPhase.WEEKEND
        print(f"[OK] Sunday blocked: {reason}")
    
    def test_fixed_holidays_blocked(self):
        """
        Test: Fixed Korean holidays should be blocked
        """
        service = MarketHoursService()
        
        holidays = [
            (datetime(2026, 1, 1, 10, 0), "New Year's Day"),
            (datetime(2026, 3, 1, 10, 0), "Independence Movement Day"),
            (datetime(2026, 5, 5, 10, 0), "Children's Day"),
            (datetime(2026, 6, 6, 10, 0), "Memorial Day"),
            (datetime(2026, 8, 15, 10, 0), "Liberation Day"),
            (datetime(2026, 10, 3, 10, 0), "National Foundation Day"),
            (datetime(2026, 10, 9, 10, 0), "Hangul Day"),
            (datetime(2026, 12, 25, 10, 0), "Christmas"),
        ]
        
        for holiday_time, holiday_name in holidays:
            is_allowed, phase, reason = service.is_trading_allowed(holiday_time)
            assert not is_allowed, f"Trading should be blocked on {holiday_name}"
            # Phase can be HOLIDAY or WEEKEND if the holiday falls on a weekend
            assert phase in (MarketPhase.HOLIDAY, MarketPhase.WEEKEND), \
                f"{holiday_name} should be HOLIDAY or WEEKEND, got {phase}"
            print(f"[OK] {holiday_name} blocked: {reason}")
    
    def test_get_next_trading_time(self):
        """
        Test: Calculate next trading session correctly
        """
        service = MarketHoursService()
        
        # Test from various times
        test_cases = [
            (datetime(2026, 2, 10, 7, 0), "2026-02-10 09:00"),  # Before open today -> today
            (datetime(2026, 2, 10, 16, 0), "2026-02-11 09:00"),  # After close -> tomorrow
            # Feb 14 (Sat) -> Feb 16-18 are Seollal holidays -> next open Feb 19 (Thu)
            (datetime(2026, 2, 14, 12, 0), "2026-02-19 09:00"),
            # Feb 15 (Sun) -> same: Feb 16-18 holidays -> next open Feb 19 (Thu)
            (datetime(2026, 2, 15, 12, 0), "2026-02-19 09:00"),
        ]
        
        for test_time, expected_date in test_cases:
            next_open = service.get_next_trading_time(test_time)
            expected = datetime.fromisoformat(expected_date)
            
            assert next_open.date() == expected.date(), \
                f"Next open should be {expected_date} for {test_time}"
            assert next_open.time() == time(9, 0), "Next open should be at 09:00"
            print(f"[OK] From {test_time}: Next open is {next_open}")
    
    def test_get_market_status(self):
        """
        Test: Market status returns comprehensive information
        """
        service = MarketHoursService()
        
        test_time = datetime(2026, 2, 10, 12, 0, 0)  # Monday noon
        status = service.get_market_status(test_time)
        
        # Validate structure
        assert "is_open" in status
        assert "current_phase" in status
        assert "reason" in status
        assert "current_time" in status
        assert "next_open" in status
        assert "regular_hours" in status
        assert "extended_hours" in status
        
        # Validate content
        assert status["is_open"] is True
        assert status["current_phase"] == MarketPhase.REGULAR.value
        assert "09:00" in status["regular_hours"]["open"]
        assert "15:30" in status["regular_hours"]["close"]
        
        print(f"[OK] Market status retrieved successfully:")
        print(f"   Open: {status['is_open']}")
        print(f"   Phase: {status['current_phase']}")
        print(f"   Reason: {status['reason']}")
    
    def test_closing_auction_period(self):
        """
        Test: Closing auction period (15:20-15:30) is correctly identified
        """
        service = MarketHoursService()
        
        auction_time = datetime(2026, 2, 10, 15, 25, 0)  # During closing auction
        is_allowed, phase, reason = service.is_trading_allowed(auction_time)
        
        assert is_allowed, "Trading should be allowed during closing auction"
        assert phase == MarketPhase.CLOSING_AUCTION
        assert "closing auction" in reason.lower()
        print(f"[OK] Closing auction period: {reason}")
    
    def test_lunar_holidays_blocked(self):
        """
        Test: Lunar calendar holidays (Seollal, Chuseok, Buddha's Birthday) should be blocked
        Uses 2026 dates from KASI pre-computed table.
        """
        service = MarketHoursService()

        lunar_holidays = [
            # Seollal 2026 (설날 3일: 전날/당일/다음날)
            (datetime(2026, 2, 16, 10, 0), "Seollal Eve (설날 전날)"),
            (datetime(2026, 2, 17, 10, 0), "Seollal (설날 당일)"),
            (datetime(2026, 2, 18, 10, 0), "Seollal Day After (설날 다음날)"),
            # Chuseok 2026 (추석 3일)
            (datetime(2026, 9, 24, 10, 0), "Chuseok Eve (추석 전날)"),
            (datetime(2026, 9, 25, 10, 0), "Chuseok (추석 당일)"),
            (datetime(2026, 9, 26, 10, 0), "Chuseok Day After (추석 다음날)"),
            # Buddha's Birthday 2026 (석가탄신일)
            (datetime(2026, 5, 24, 10, 0), "Buddha's Birthday (석가탄신일)"),
        ]

        for holiday_time, holiday_name in lunar_holidays:
            is_allowed, phase, reason = service.is_trading_allowed(holiday_time)
            assert not is_allowed, f"Trading should be blocked on {holiday_name}"
            # Lunar holiday may fall on a weekend
            assert phase in (MarketPhase.HOLIDAY, MarketPhase.WEEKEND), \
                f"{holiday_name} should be HOLIDAY or WEEKEND, got {phase}"
            print(f"[OK] {holiday_name} ({holiday_time.date()}) blocked: {reason}")

    def test_lunar_holidays_multi_year(self):
        """
        Test: Lunar holiday lookup table covers years 2024-2035
        Verifies that at least Seollal and Chuseok are registered for each year.
        """
        service = MarketHoursService()

        # One representative date per year
        seollal_samples = {
            2024: datetime(2024, 2, 10, 10, 0),   # Seollal
            2025: datetime(2025, 1, 29, 10, 0),
            2026: datetime(2026, 2, 17, 10, 0),
            2027: datetime(2027, 2, 6, 10, 0),
            2028: datetime(2028, 1, 26, 10, 0),
            2029: datetime(2029, 2, 13, 10, 0),
            2030: datetime(2030, 2, 3, 10, 0),
            2031: datetime(2031, 1, 23, 10, 0),
            2032: datetime(2032, 2, 11, 10, 0),
            2033: datetime(2033, 1, 31, 10, 0),
            2034: datetime(2034, 2, 19, 10, 0),
            2035: datetime(2035, 2, 8, 10, 0),
        }

        for year, dt in seollal_samples.items():
            is_holiday = service._is_holiday(dt)
            assert is_holiday, f"Seollal {year} ({dt.date()}) should be recognized as holiday"
            print(f"[OK] Seollal {year}: {dt.date()} recognized")

        chuseok_samples = {
            2024: datetime(2024, 9, 17, 10, 0),
            2025: datetime(2025, 10, 6, 10, 0),
            2026: datetime(2026, 9, 25, 10, 0),
            2027: datetime(2027, 9, 15, 10, 0),
            2028: datetime(2028, 10, 3, 10, 0),
            2029: datetime(2029, 9, 22, 10, 0),
            2030: datetime(2030, 9, 12, 10, 0),
            2031: datetime(2031, 10, 1, 10, 0),
            2032: datetime(2032, 9, 19, 10, 0),
            2033: datetime(2033, 9, 8, 10, 0),
            2034: datetime(2034, 9, 27, 10, 0),
            2035: datetime(2035, 9, 16, 10, 0),
        }

        for year, dt in chuseok_samples.items():
            is_holiday = service._is_holiday(dt)
            assert is_holiday, f"Chuseok {year} ({dt.date()}) should be recognized as holiday"
            print(f"[OK] Chuseok {year}: {dt.date()} recognized")

    def test_buddha_birthday_multi_year(self):
        """
        Test: Buddha's Birthday is recognized across all supported years
        """
        service = MarketHoursService()

        buddha_dates = {
            2024: datetime(2024, 5, 15, 10, 0),
            2025: datetime(2025, 5, 5, 10, 0),
            2026: datetime(2026, 5, 24, 10, 0),
            2027: datetime(2027, 5, 13, 10, 0),
            2028: datetime(2028, 5, 2, 10, 0),
            2029: datetime(2029, 5, 20, 10, 0),
            2030: datetime(2030, 5, 9, 10, 0),
            2031: datetime(2031, 5, 28, 10, 0),
            2032: datetime(2032, 5, 16, 10, 0),
            2033: datetime(2033, 5, 6, 10, 0),
            2034: datetime(2034, 5, 25, 10, 0),
            2035: datetime(2035, 5, 15, 10, 0),
        }

        for year, dt in buddha_dates.items():
            is_holiday = service._is_holiday(dt)
            assert is_holiday, f"Buddha's Birthday {year} ({dt.date()}) should be recognized"
            print(f"[OK] Buddha's Birthday {year}: {dt.date()} recognized")

    def test_next_trading_time_skips_lunar_holidays(self):
        """
        Test: get_next_trading_time correctly skips consecutive lunar holiday days
        
        2026 Seollal: Feb 16 (Mon), 17 (Tue), 18 (Wed) are holidays.
        From Feb 15 (Sun) -> should skip weekend + 3 holidays -> Feb 19 (Thu).
        """
        service = MarketHoursService()

        # From Sunday Feb 15 -> next open should be Thu Feb 19
        from_sunday = datetime(2026, 2, 15, 12, 0)
        next_open = service.get_next_trading_time(from_sunday)
        assert next_open.date().isoformat() == "2026-02-19", \
            f"Expected 2026-02-19 but got {next_open.date()}"
        print(f"[OK] From Sun {from_sunday.date()} -> next open {next_open.date()}")

        # From Friday Feb 13 after close -> Mon-Wed are holidays -> Thu Feb 19
        from_friday_close = datetime(2026, 2, 13, 16, 0)
        next_open = service.get_next_trading_time(from_friday_close)
        assert next_open.date().isoformat() == "2026-02-19", \
            f"Expected 2026-02-19 but got {next_open.date()}"
        print(f"[OK] From Fri {from_friday_close.date()} after close -> next open {next_open.date()}")

        # From within a Seollal day (Feb 17 Tue morning) -> still holiday -> Feb 19
        from_seollal = datetime(2026, 2, 17, 7, 0)
        next_open = service.get_next_trading_time(from_seollal)
        assert next_open.date().isoformat() == "2026-02-19", \
            f"Expected 2026-02-19 but got {next_open.date()}"
        print(f"[OK] From Seollal {from_seollal.date()} -> next open {next_open.date()}")

    def test_non_holiday_weekday_not_blocked(self):
        """
        Test: A regular weekday near lunar holidays should not be blocked
        """
        service = MarketHoursService()

        # Feb 19, 2026 (Thu) -- day after Seollal holidays end
        normal_day = datetime(2026, 2, 19, 10, 0)
        is_allowed, phase, reason = service.is_trading_allowed(normal_day)
        assert is_allowed, f"Feb 19 should be a normal trading day but got: {reason}"
        assert phase == MarketPhase.REGULAR
        print(f"[OK] {normal_day.date()} is a normal trading day")

        # Sep 23, 2026 (Wed) -- day before Chuseok begins
        before_chuseok = datetime(2026, 9, 23, 10, 0)
        is_allowed, phase, reason = service.is_trading_allowed(before_chuseok)
        assert is_allowed, f"Sep 23 should be a normal trading day but got: {reason}"
        print(f"[OK] {before_chuseok.date()} (before Chuseok) is a normal trading day")

    def test_singleton_instance(self):
        """
        Test: get_market_hours_service() returns singleton instance
        """
        service1 = get_market_hours_service()
        service2 = get_market_hours_service()
        
        assert service1 is service2, "Should return same singleton instance"
        print("[OK] Singleton pattern working correctly")


@pytest.mark.integration
@pytest.mark.requires_infra
@pytest.mark.asyncio
async def test_market_hours_integration_with_trading_api():
    """
    Integration test: Market hours validation in trading API
    
    Tests that trading orders are blocked outside market hours
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from datetime import datetime
    from unittest.mock import patch
    
    client = TestClient(app)
    
    # Login first
    login_response = client.post(
        "/api/v1/auth/login",
        json={"username": "trader", "password": "trader123"}
    )
    
    if login_response.status_code != 200:
        pytest.skip("Auth not configured")
    
    auth_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
    
    # Test order during market hours (should succeed price check, may fail on other validations)
    with patch('backend.app.api.routers.trading.get_market_hours_service') as mock_service:
        # Mock market hours service to return "market open"
        mock_instance = mock_service.return_value
        mock_instance.is_trading_allowed.return_value = (True, MarketPhase.REGULAR, "Regular trading hours")
        
        order_request = {
            "symbol": "005930",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 10,
            "price": 70000
        }
        
        response = client.post(
            "/api/v1/trading/orders",
            json=order_request,
            headers=auth_headers
        )
        
        # Should not fail due to market hours
        if response.status_code == 400:
            error_detail = response.json().get("detail", {})
            assert error_detail.get("error_code") != "MARKET_CLOSED", \
                "Should not be blocked for market hours when market is open"
        
        print("[OK] Order not blocked during market hours")
    
    # Test order outside market hours (should fail with MARKET_CLOSED)
    with patch('backend.app.api.routers.trading.get_market_hours_service') as mock_service:
        # Mock market hours service to return "market closed"
        mock_instance = mock_service.return_value
        mock_instance.is_trading_allowed.return_value = (
            False,
            MarketPhase.CLOSED,
            "Market is closed"
        )
        mock_instance.get_market_status.return_value = {
            "is_open": False,
            "current_phase": "closed",
            "reason": "Market closed"
        }
        
        response = client.post(
            "/api/v1/trading/orders",
            json=order_request,
            headers=auth_headers
        )
        
        assert response.status_code == 400, "Order should be rejected when market is closed"
        
        error_detail = response.json().get("detail", {})
        assert error_detail.get("error_code") == "MARKET_CLOSED", \
            "Should return MARKET_CLOSED error code"
        assert "market_phase" in error_detail, "Should include market phase"
        assert "market_status" in error_detail, "Should include market status"
        
        print("[OK] Order correctly blocked outside market hours")
        print(f"   Error: {error_detail.get('message')}")
        print(f"   Phase: {error_detail.get('market_phase')}")


# ============================================================================
# TEST SUMMARY
# ============================================================================

"""
[OK] MARKET HOURS VALIDATION TEST SUMMARY

**Test Coverage:**
- [OK] Regular trading hours (09:00-15:30)
- [OK] Pre-market hours (08:00-09:00)
- [OK] After-hours trading (15:30-16:00)
- [OK] Closing auction period (15:20-15:30)
- [OK] Market closed periods
- [OK] Weekend blocking
- [OK] Holiday blocking (fixed holidays)
- [OK] Next trading time calculation
- [OK] Market status API
- [OK] Integration with trading API

**Korean Market Hours (KRX):**
- Pre-market: 08:00 - 09:00 (orders only)
- Regular: 09:00 - 15:30
- Closing auction: 15:20 - 15:30 (동시호가)
- After-hours: 15:30 - 16:00 (시간외 단일가)

**Implementation Status:**
- [OK] Backend service implemented
- [OK] Trading API integration complete
- [OK] Comprehensive unit tests
- [OK] Integration test with mocking
- [OK] Lunar calendar holidays (Seollal, Chuseok, Buddha's Birthday) -- KASI 2024-2035
- [WARN] TODO: External holiday calendar API integration (for dynamic updates beyond 2035)

**Priority:** P0 - Essential trading safeguard
"""
