"""
Watchlist Monitor Tests

WatchlistMonitor 모듈의 단위 테스트 스위트
종목 관리, 틱 처리, 알림 조건, 쿨다운(중복 방지), 기준데이터 프리로드 테스트
"""

import pytest
from datetime import datetime, time, timedelta
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
import pandas as pd
import numpy as np

from tradingbot.app.services.watchlist_monitor import (
    AlertType,
    Alert,
    SymbolMonitorConfig,
    MonitorConfig,
    WatchlistMonitor,
)


# ============================================
# Test Suite: AlertType Enum
# ============================================


class TestAlertType:
    """AlertType 열거형 테스트"""

    def test_alert_type_values(self):
        """한국어 값 확인"""
        assert AlertType.BREAKOUT.value == "돌파"
        assert AlertType.SUPPORT_TOUCH.value == "지지선터치"
        assert AlertType.VOLUME_SURGE.value == "거래량급증"
        assert AlertType.PRICE_CHANGE.value == "가격변동"
        assert AlertType.NEW_HIGH.value == "신고가"
        assert AlertType.TARGET_REACHED.value == "목표가도달"

    def test_alert_type_is_str(self):
        """str 타입으로 비교 가능"""
        assert AlertType.BREAKOUT == "돌파"


# ============================================
# Test Suite: Alert
# ============================================


class TestAlert:
    """Alert 데이터클래스 테스트"""

    def test_str_representation(self):
        """알림 문자열 표현"""
        alert = Alert(
            alert_type=AlertType.BREAKOUT,
            symbol="005930",
            name="삼성전자",
            message="저항선 돌파!",
            price=73000,
            change_pct=2.5,
        )
        text = str(alert)
        assert "돌파" in text
        assert "005930" in text
        assert "삼성전자" in text
        assert "73,000" in text


# ============================================
# Test Suite: SymbolMonitorConfig
# ============================================


class TestSymbolMonitorConfig:
    """SymbolMonitorConfig 기본값 테스트"""

    def test_default_values(self):
        """기본값 확인"""
        cfg = SymbolMonitorConfig(symbol="005930")
        assert cfg.symbol == "005930"
        assert cfg.ma20 == 0.0
        assert cfg.prev_close == 0.0
        assert cfg.prev_volume == 0
        assert cfg.today_volume == 0
        assert cfg.today_low == float("inf")
        assert not cfg.breakout_alerted
        assert not cfg.volume_surge_alerted

    def test_custom_values(self):
        """커스텀 설정"""
        cfg = SymbolMonitorConfig(
            symbol="005930",
            name="삼성전자",
            resistance_price=75000,
            ma20=70000,
            ma60=65000,
            prev_close=72000,
            prev_volume=15_000_000,
            high_52w=78000,
        )
        assert cfg.resistance_price == 75000
        assert cfg.high_52w == 78000


# ============================================
# Test Suite: MonitorConfig
# ============================================


class TestMonitorConfig:
    """MonitorConfig 설정값 테스트"""

    def test_default_values(self):
        """기본 설정"""
        cfg = MonitorConfig()
        assert cfg.volume_surge_ratio == 0.5
        assert cfg.volume_check_before == time(10, 0)
        assert cfg.price_change_threshold_pct == 3.0
        assert cfg.support_touch_range_pct == 0.5
        assert cfg.alert_cooldown_seconds == 300


# ============================================
# Test Suite: WatchlistMonitor - Symbol Management
# ============================================


class TestSymbolManagement:
    """종목 관리 테스트"""

    def test_set_watchlist(self):
        """워치리스트 설정"""
        monitor = WatchlistMonitor()
        symbols = [
            SymbolMonitorConfig(symbol="005930", name="삼성전자"),
            SymbolMonitorConfig(symbol="000660", name="SK하이닉스"),
        ]
        monitor.set_watchlist(symbols)
        assert len(monitor.get_symbols()) == 2
        assert "005930" in monitor.get_symbols()

    def test_set_watchlist_max_30(self):
        """최대 30개 제한"""
        monitor = WatchlistMonitor()
        symbols = [
            SymbolMonitorConfig(symbol=f"{i:06d}") for i in range(40)
        ]
        monitor.set_watchlist(symbols)
        assert len(monitor.get_symbols()) == 30

    def test_add_symbol(self):
        """종목 추가"""
        monitor = WatchlistMonitor()
        result = monitor.add_symbol(
            SymbolMonitorConfig(symbol="005930", name="삼성전자")
        )
        assert result is True
        assert "005930" in monitor.get_symbols()

    def test_add_symbol_max_reached(self):
        """30개 초과 시 추가 실패"""
        monitor = WatchlistMonitor()
        for i in range(30):
            monitor.add_symbol(SymbolMonitorConfig(symbol=f"{i:06d}"))

        result = monitor.add_symbol(SymbolMonitorConfig(symbol="999999"))
        assert result is False
        assert len(monitor.get_symbols()) == 30

    def test_remove_symbol(self):
        """종목 제거"""
        monitor = WatchlistMonitor()
        monitor.add_symbol(SymbolMonitorConfig(symbol="005930"))
        monitor.add_symbol(SymbolMonitorConfig(symbol="000660"))

        result = monitor.remove_symbol("005930")
        assert result is True
        assert "005930" not in monitor.get_symbols()
        assert len(monitor.get_symbols()) == 1

    def test_remove_nonexistent_symbol(self):
        """존재하지 않는 종목 제거 시 False"""
        monitor = WatchlistMonitor()
        result = monitor.remove_symbol("999999")
        assert result is False

    def test_set_watchlist_clears_previous(self):
        """set_watchlist은 기존 목록을 덮어씀"""
        monitor = WatchlistMonitor()
        monitor.add_symbol(SymbolMonitorConfig(symbol="005930"))
        
        monitor.set_watchlist([
            SymbolMonitorConfig(symbol="000660"),
        ])
        assert monitor.get_symbols() == ["000660"]


# ============================================
# Test Suite: WatchlistMonitor - Tick Processing & Alerts
# ============================================


class TestTickProcessing:
    """체결 틱 처리 및 알림 조건 테스트"""

    def _make_monitor(self) -> WatchlistMonitor:
        config = MonitorConfig(
            volume_surge_ratio=0.5,
            price_change_threshold_pct=3.0,
            support_touch_range_pct=0.5,
            alert_cooldown_seconds=300,
        )
        monitor = WatchlistMonitor(config=config)
        return monitor

    def _add_stock(
        self,
        monitor: WatchlistMonitor,
        symbol: str = "005930",
        **kwargs,
    ) -> SymbolMonitorConfig:
        defaults = dict(
            symbol=symbol,
            name="삼성전자",
            resistance_price=75000,
            ma20=70000,
            ma60=65000,
            ma120=60000,
            high_52w=78000,
            prev_close=72000,
            prev_volume=15_000_000,
        )
        defaults.update(kwargs)
        cfg = SymbolMonitorConfig(**defaults)
        monitor._symbols[symbol] = cfg
        return cfg

    # -- 돌파 알림 --

    def test_breakout_alert(self):
        """저항선 돌파 -> BREAKOUT 알림"""
        monitor = self._make_monitor()
        self._add_stock(monitor, resistance_price=75000)

        monitor._process_tick(
            symbol="005930",
            price=75100,
            change_pct=2.0,  # 3% 미만으로 PRICE_CHANGE 미발생
            tick_volume=5000,
            cum_volume=3_000_000,
            trade_time="093000",
            raw_data={},
        )

        breakout_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.BREAKOUT]
        assert len(breakout_alerts) == 1
        assert breakout_alerts[0].symbol == "005930"
        assert breakout_alerts[0].priority == "high"

    def test_breakout_alert_not_repeated(self):
        """돌파 알림은 1회만 발생"""
        monitor = self._make_monitor()
        self._add_stock(monitor, resistance_price=75000)

        for _ in range(3):
            monitor._process_tick(
                symbol="005930", price=75100, change_pct=4.3,
                tick_volume=5000, cum_volume=3_000_000,
                trade_time="093000", raw_data={},
            )

        breakout_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.BREAKOUT]
        assert len(breakout_alerts) == 1

    def test_no_breakout_below_resistance(self):
        """저항선 미돌파 시 알림 없음"""
        monitor = self._make_monitor()
        self._add_stock(monitor, resistance_price=75000)

        monitor._process_tick(
            symbol="005930", price=74000, change_pct=2.8,
            tick_volume=5000, cum_volume=3_000_000,
            trade_time="093000", raw_data={},
        )

        breakout_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.BREAKOUT]
        assert len(breakout_alerts) == 0

    # -- 52주 신고가 알림 --

    def test_new_52w_high_alert(self):
        """52주 신고가 돌파 -> NEW_HIGH 알림"""
        monitor = self._make_monitor()
        self._add_stock(monitor, high_52w=78000, resistance_price=0)

        monitor._process_tick(
            symbol="005930", price=78500, change_pct=9.0,
            tick_volume=10000, cum_volume=5_000_000,
            trade_time="100500", raw_data={},
        )

        new_high_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.NEW_HIGH]
        assert len(new_high_alerts) == 1
        assert new_high_alerts[0].priority == "high"

    # -- 지지선 터치 알림 --

    def test_support_touch_alert(self):
        """이평선 근접 -> SUPPORT_TOUCH 알림"""
        monitor = self._make_monitor()
        self._add_stock(
            monitor,
            ma20=70000,
            resistance_price=0,  # 돌파 알림 비활성화
            high_52w=0,          # 신고가 알림 비활성화
        )

        # ma20=70000, ±0.5% -> 69650~70350 구간
        monitor._process_tick(
            symbol="005930", price=70100, change_pct=-2.6,
            tick_volume=3000, cum_volume=2_000_000,
            trade_time="101500", raw_data={},
        )

        support_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.SUPPORT_TOUCH]
        assert len(support_alerts) == 1
        assert support_alerts[0].priority == "medium"

    def test_no_support_touch_when_far(self):
        """이평선에서 멀 때 알림 없음"""
        monitor = self._make_monitor()
        self._add_stock(
            monitor, ma20=70000, resistance_price=0, high_52w=0,
        )

        # 72000은 ma20=70000에서 2.86% 떨어져있음 (>0.5%)
        monitor._process_tick(
            symbol="005930", price=72000, change_pct=0.0,
            tick_volume=3000, cum_volume=2_000_000,
            trade_time="101500", raw_data={},
        )

        support_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.SUPPORT_TOUCH]
        assert len(support_alerts) == 0

    # -- 거래량 급증 알림 --

    def test_volume_surge_alert(self):
        """오전 10시 전, 전일 50%+ 양봉 -> VOLUME_SURGE"""
        monitor = self._make_monitor()
        cfg = self._add_stock(
            monitor, prev_volume=10_000_000,
            resistance_price=0, high_52w=0,
        )
        # today_open 설정 (양봉 체크용)
        cfg.today_open = 71000

        # 시간을 09:30으로 모의
        with patch(
            "tradingbot.app.services.watchlist_monitor.datetime"
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2025, 1, 15, 9, 30)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)

            monitor._process_tick(
                symbol="005930", price=72000, change_pct=0.0,
                tick_volume=100000, cum_volume=5_500_000,  # 55% of prev
                trade_time="093000", raw_data={},
            )

        volume_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.VOLUME_SURGE]
        assert len(volume_alerts) == 1
        assert volume_alerts[0].priority == "high"

    def test_no_volume_surge_after_10am(self):
        """오전 10시 이후 거래량 급증 알림 비활성"""
        monitor = self._make_monitor()
        cfg = self._add_stock(
            monitor, prev_volume=10_000_000,
            resistance_price=0, high_52w=0,
        )
        cfg.today_open = 71000

        with patch(
            "tradingbot.app.services.watchlist_monitor.datetime"
        ) as mock_dt:
            mock_dt.now.return_value = datetime(2025, 1, 15, 10, 30)
            mock_dt.side_effect = lambda *a, **kw: datetime(*a, **kw)

            monitor._process_tick(
                symbol="005930", price=72000, change_pct=0.0,
                tick_volume=100000, cum_volume=8_000_000,
                trade_time="103000", raw_data={},
            )

        volume_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.VOLUME_SURGE]
        assert len(volume_alerts) == 0

    # -- 가격 변동 알림 --

    def test_price_change_alert(self):
        """3%+ 변동 -> PRICE_CHANGE 알림"""
        monitor = self._make_monitor()
        self._add_stock(
            monitor, resistance_price=0, high_52w=0,
        )

        monitor._process_tick(
            symbol="005930", price=74500, change_pct=3.5,
            tick_volume=5000, cum_volume=3_000_000,
            trade_time="100000", raw_data={},
        )

        price_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.PRICE_CHANGE]
        assert len(price_alerts) == 1

    def test_price_change_5pct_high_priority(self):
        """5%+ 변동 시 high priority"""
        monitor = self._make_monitor()
        self._add_stock(monitor, resistance_price=0, high_52w=0)

        monitor._process_tick(
            symbol="005930", price=76000, change_pct=5.5,
            tick_volume=5000, cum_volume=3_000_000,
            trade_time="100000", raw_data={},
        )

        price_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.PRICE_CHANGE]
        assert len(price_alerts) == 1
        assert price_alerts[0].priority == "high"

    def test_no_price_change_alert_below_threshold(self):
        """3% 미만 변동 -> 알림 없음"""
        monitor = self._make_monitor()
        self._add_stock(monitor, resistance_price=0, high_52w=0)

        monitor._process_tick(
            symbol="005930", price=73000, change_pct=1.5,
            tick_volume=5000, cum_volume=3_000_000,
            trade_time="100000", raw_data={},
        )

        price_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.PRICE_CHANGE]
        assert len(price_alerts) == 0

    # -- 목표가 도달 알림 --

    def test_target_reached_alert(self):
        """목표가 도달 -> TARGET_REACHED"""
        monitor = self._make_monitor()
        self._add_stock(
            monitor,
            resistance_price=0, high_52w=0,
            target_price=80000,
        )

        # target_price에 도달하는 틱은 _process_tick 코드에서 target_price > 0 && price >= target_price일 때 처리
        # 단, 이 기능은 cooldown 체크를 거침
        monitor._process_tick(
            symbol="005930", price=80500, change_pct=0.5,
            tick_volume=5000, cum_volume=3_000_000,
            trade_time="100000", raw_data={},
        )

        target_alerts = [a for a in monitor.get_alerts() if a.alert_type == AlertType.TARGET_REACHED]
        assert len(target_alerts) == 1

    # -- 당일 데이터 업데이트 --

    def test_today_data_updated(self):
        """틱 처리 후 당일 데이터 누적"""
        monitor = self._make_monitor()
        cfg = self._add_stock(monitor, resistance_price=0, high_52w=0)

        # 첫 틱
        monitor._process_tick(
            symbol="005930", price=72000, change_pct=0.0,
            tick_volume=5000, cum_volume=1_000_000,
            trade_time="090100", raw_data={},
        )
        assert cfg.today_open == 72000
        assert cfg.today_high == 72000
        assert cfg.today_low == 72000
        assert cfg.last_price == 72000
        assert cfg.today_volume == 1_000_000

        # 고가 갱신
        monitor._process_tick(
            symbol="005930", price=73000, change_pct=1.4,
            tick_volume=3000, cum_volume=1_500_000,
            trade_time="093000", raw_data={},
        )
        assert cfg.today_high == 73000
        assert cfg.today_low == 72000  # 유지

        # 저가 갱신
        monitor._process_tick(
            symbol="005930", price=71000, change_pct=-1.4,
            tick_volume=3000, cum_volume=2_000_000,
            trade_time="100000", raw_data={},
        )
        assert cfg.today_low == 71000

    def test_unknown_symbol_ignored(self):
        """등록 안 된 종목 틱은 무시"""
        monitor = self._make_monitor()
        self._add_stock(monitor, symbol="005930")

        # 등록 안 된 종목
        monitor._process_tick(
            symbol="999999", price=50000, change_pct=0.0,
            tick_volume=100, cum_volume=100,
            trade_time="093000", raw_data={},
        )
        assert len(monitor.get_alerts()) == 0


# ============================================
# Test Suite: Cooldown (중복 방지)
# ============================================


class TestCooldown:
    """알림 쿨다운 시스템 테스트"""

    def test_first_alert_always_passes(self):
        """첫 알림은 항상 통과"""
        monitor = WatchlistMonitor(config=MonitorConfig(alert_cooldown_seconds=300))
        assert monitor._check_cooldown("test_key") is True

    def test_consecutive_alert_blocked(self):
        """연속 알림 차단"""
        monitor = WatchlistMonitor(config=MonitorConfig(alert_cooldown_seconds=300))
        monitor._check_cooldown("test_key")
        assert monitor._check_cooldown("test_key") is False

    def test_cooldown_expires(self):
        """쿨다운 만료 후 알림 가능"""
        monitor = WatchlistMonitor(config=MonitorConfig(alert_cooldown_seconds=1))
        monitor._check_cooldown("test_key")

        # 히스토리의 시간을 과거로 조작
        monitor._alert_history["test_key"] = datetime.now() - timedelta(seconds=10)

        assert monitor._check_cooldown("test_key") is True

    def test_different_keys_independent(self):
        """다른 키는 독립적"""
        monitor = WatchlistMonitor(config=MonitorConfig(alert_cooldown_seconds=300))
        monitor._check_cooldown("key_a")
        assert monitor._check_cooldown("key_b") is True


# ============================================
# Test Suite: Alert Callback
# ============================================


class TestAlertCallback:
    """알림 콜백 호출 테스트"""

    def test_sync_callback(self):
        """동기 콜백 정상 호출"""
        received = []

        def on_alert(alert):
            received.append(alert)

        monitor = WatchlistMonitor(alert_callback=on_alert)
        cfg = SymbolMonitorConfig(
            symbol="005930", name="삼성전자",
            resistance_price=75000,
        )
        monitor._symbols["005930"] = cfg

        monitor._process_tick(
            symbol="005930", price=75100, change_pct=2.0,  # 3% 미만
            tick_volume=5000, cum_volume=3_000_000,
            trade_time="093000", raw_data={},
        )

        breakout_received = [a for a in received if a.alert_type == AlertType.BREAKOUT]
        assert len(breakout_received) == 1


# ============================================
# Test Suite: WatchlistMonitor - Public API
# ============================================


class TestPublicAPI:
    """공개 API 메서드 테스트"""

    def test_get_status(self):
        """상태 딕셔너리"""
        monitor = WatchlistMonitor()
        monitor._symbols["005930"] = SymbolMonitorConfig(symbol="005930")

        status = monitor.get_status()
        assert status["is_running"] is False
        assert status["symbol_count"] == 1
        assert "005930" in status["symbols"]

    def test_get_alerts_limit(self):
        """알림 조회 건수 제한"""
        monitor = WatchlistMonitor()
        for i in range(100):
            monitor._alerts.append(
                Alert(
                    alert_type=AlertType.PRICE_CHANGE,
                    symbol="005930",
                    price=70000 + i * 100,
                )
            )
        assert len(monitor.get_alerts(limit=10)) == 10

    def test_get_alerts_by_symbol(self):
        """종목별 알림 필터"""
        monitor = WatchlistMonitor()
        monitor._alerts.append(Alert(alert_type=AlertType.BREAKOUT, symbol="005930"))
        monitor._alerts.append(Alert(alert_type=AlertType.BREAKOUT, symbol="000660"))
        monitor._alerts.append(Alert(alert_type=AlertType.VOLUME_SURGE, symbol="005930"))

        alerts_005930 = monitor.get_alerts_by_symbol("005930")
        assert len(alerts_005930) == 2

    def test_reset_daily_alerts(self):
        """일일 알림 상태 초기화"""
        monitor = WatchlistMonitor()
        cfg = SymbolMonitorConfig(symbol="005930")
        cfg.breakout_alerted = True
        cfg.volume_surge_alerted = True
        cfg.today_volume = 5_000_000
        cfg.today_high = 75000
        monitor._symbols["005930"] = cfg
        monitor._alert_history["some_key"] = datetime.now()

        monitor.reset_daily_alerts()

        assert cfg.breakout_alerted is False
        assert cfg.volume_surge_alerted is False
        assert cfg.today_volume == 0
        assert cfg.today_high == 0.0
        assert cfg.today_low == float("inf")
        assert len(monitor._alert_history) == 0

    def test_stop(self):
        """감시 중지"""
        monitor = WatchlistMonitor()
        monitor._is_running = True
        monitor.stop()
        assert monitor._is_running is False

    def test_summary(self):
        """요약 문자열"""
        monitor = WatchlistMonitor()
        monitor._symbols["005930"] = SymbolMonitorConfig(symbol="005930")
        monitor._alerts.append(Alert(alert_type=AlertType.BREAKOUT, symbol="005930"))

        text = monitor.summary()
        assert "감시 종목" in text
        assert "중지" in text  # is_running=False
        assert "알림" in text


# ============================================
# Test Suite: WatchlistMonitor - Start (No Symbols)
# ============================================


class TestStartValidation:
    """시작 전 검증 테스트"""

    @pytest.mark.asyncio
    async def test_start_without_symbols(self):
        """종목 없이 start() 호출 시 즉시 반환"""
        monitor = WatchlistMonitor()
        await monitor.start()  # 로그만 남기고 반환

    @pytest.mark.asyncio
    async def test_start_async_without_symbols(self):
        """종목 없이 start_async() 호출 시 즉시 반환"""
        monitor = WatchlistMonitor()
        await monitor.start_async()
