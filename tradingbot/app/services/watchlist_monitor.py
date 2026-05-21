"""Watchlist Monitor -- KIS WebSocket 실시간 관심종목 감시 서비스.

30개 관심종목을 한국투자증권 WebSocket으로 연결하여:
1. 실시간 체결가 모니터링 (H0STCNT0)
2. 돌파/지지/거래량/가격변동/52주신고가 알림
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Any, Callable, Optional

import pandas as pd

from shared.core.logger import get_logger

from .monitor_types import (
    Alert,
    AlertType,
    MonitorConfig,
    SymbolMonitorConfig,
)

# Re-export types for backward compatibility
__all__ = [
    "WatchlistMonitor",
    "Alert",
    "AlertType",
    "MonitorConfig",
    "SymbolMonitorConfig",
]

logger = get_logger(__name__)


class WatchlistMonitor:
    """KIS WebSocket 기반 관심종목 실시간 감시 서비스.

    최대 30개 종목을 실시간 체결가(H0STCNT0) WebSocket으로 구독하고,
    사전 설정된 조건에 따라 알림을 발생시킵니다.
    KIS WebSocket 최대 구독 수: 40개 -> 30종목 + 여유분 10개.
    """

    MAX_SYMBOLS = 30

    def __init__(
        self,
        config: Optional[MonitorConfig] = None,
        alert_callback: Optional[Callable[[Alert], Any]] = None,
    ):
        """모니터 초기화.

        Args:
            config: 모니터링 설정.
            alert_callback: 알림 발생 시 호출할 콜백 (async/sync 모두 지원).
        """
        self.config = config or MonitorConfig()
        self._alert_callback = alert_callback
        self._symbols: dict[str, SymbolMonitorConfig] = {}
        self._alerts: list[Alert] = []
        self._is_running = False
        self._ws = None
        self._alert_history: dict[str, datetime] = {}

        from shared.core.config import settings
        self._env_dv = settings.kis_env_dv

    # --------------------------------------------------------------
    # 종목 관리
    # --------------------------------------------------------------

    def set_watchlist(self, symbols: list[SymbolMonitorConfig]) -> None:
        """감시할 종목 리스트를 설정한다."""
        self._symbols.clear()
        for s in symbols[: self.MAX_SYMBOLS]:
            self._symbols[s.symbol] = s

        logger.info(
            "Watchlist updated: %d symbols -- %s",
            len(self._symbols),
            [s.symbol for s in symbols[: min(5, len(symbols))]]
            + (["..."] if len(symbols) > 5 else []),
        )

    def add_symbol(self, symbol_config: SymbolMonitorConfig) -> bool:
        """종목 추가 (최대 30개)."""
        if len(self._symbols) >= self.MAX_SYMBOLS:
            logger.warning(
                "Cannot add symbol %s: max %d symbols reached",
                symbol_config.symbol,
                self.MAX_SYMBOLS,
            )
            return False
        self._symbols[symbol_config.symbol] = symbol_config
        return True

    def remove_symbol(self, symbol: str) -> bool:
        """종목 제거."""
        if symbol in self._symbols:
            del self._symbols[symbol]
            return True
        return False

    def get_symbols(self) -> list[str]:
        """현재 감시 중인 종목코드 리스트."""
        return list(self._symbols.keys())

    # --------------------------------------------------------------
    # WebSocket 연결 & 감시 시작
    # --------------------------------------------------------------

    async def start(self) -> None:
        """KIS WebSocket 연결 후 실시간 감시를 시작한다 (blocking)."""
        if not self._symbols:
            logger.error("No symbols to monitor. Call set_watchlist() first.")
            return

        self._is_running = True
        logger.info("Starting watchlist monitor with %d symbols...", len(self._symbols))

        try:
            from shared.clients.kis.functions import kis_auth as ka
            from shared.clients.kis.functions import domestic_stock_functions_ws as ws_funcs

            await self._preload_reference_data()

            ka.open_map.clear()
            ka.data_map.clear()

            symbol_list = list(self._symbols.keys())
            ka.add_open_map(
                name="ccnl_krx",
                request=ws_funcs.ccnl_krx,
                data=symbol_list,
                kwargs={"env_dv": "real"},
            )

            logger.info(
                "Subscribing to %d symbols via KIS WebSocket (H0STCNT0)...",
                len(symbol_list),
            )

            ws = ka.KISWebSocket(api_url="/tryitout/H0STCNT0")
            self._ws = ws
            ws.start(on_result=self._on_ws_data, result_all_data=False)

        except KeyboardInterrupt:
            logger.info("Monitor stopped by user (Ctrl+C)")
        except Exception as e:
            logger.error("Monitor failed: %s", str(e), exc_info=True)
        finally:
            self._is_running = False
            logger.info("Watchlist monitor stopped.")

    async def start_async(self) -> None:
        """비동기 WebSocket 감시 (기존 이벤트 루프 내에서 사용)."""
        if not self._symbols:
            logger.error("No symbols to monitor.")
            return

        self._is_running = True
        logger.info("Starting async watchlist monitor with %d symbols...", len(self._symbols))

        try:
            import websockets
            from shared.clients.kis.functions import kis_auth as ka
            from shared.clients.kis.functions import domestic_stock_functions_ws as ws_funcs

            await self._preload_reference_data()
            url = f"{ka.getTREnv().my_url_ws}/tryitout/H0STCNT0"
            ka.data_map.clear()

            max_retries = 5
            retry = 0
            while retry < max_retries and self._is_running:
                try:
                    async with websockets.connect(
                        url,
                        open_timeout=10,
                        close_timeout=5,
                        ping_interval=20,
                        ping_timeout=10,
                    ) as ws:
                        retry = 0  # Reset on successful connection
                        for symbol in self._symbols:
                            msg, columns = ws_funcs.ccnl_krx("1", symbol, env_dv=self._env_dv)
                            ka.add_data_map(tr_id=msg["body"]["input"]["tr_id"], columns=columns)
                            await ws.send(json.dumps(msg))
                            await asyncio.sleep(ka._smartSleep)
                            logger.info("Subscribed: %s (%s)", symbol, self._symbols[symbol].name)

                        logger.info("All %d symbols subscribed. Listening for data...", len(self._symbols))

                        async for raw in ws:
                            if not self._is_running:
                                break
                            try:
                                await self._process_ws_message(raw)
                            except Exception as e:
                                logger.warning("Error processing WS message: %s", str(e))
                except websockets.exceptions.ConnectionClosedError as e:
                    retry += 1
                    backoff = min(2 ** retry, 30)
                    logger.info(
                        "Watchlist WS closed (retry %d/%d): %s -- reconnecting in %ds",
                        retry, max_retries, e, backoff,
                    )
                    await asyncio.sleep(backoff)
                except websockets.exceptions.ConnectionClosedOK:
                    logger.info("Watchlist WS closed cleanly")
                    break

        except Exception as e:
            logger.error("Async monitor failed: %s", str(e), exc_info=True)
        finally:
            self._is_running = False

    def stop(self) -> None:
        """감시를 중지한다."""
        self._is_running = False
        logger.info("Stopping watchlist monitor...")

    # --------------------------------------------------------------
    # 데이터 처리
    # --------------------------------------------------------------

    def _on_ws_data(self, ws: Any, tr_id: str, df: pd.DataFrame, dm: dict) -> None:
        """KISWebSocket.start()의 동기 콜백."""
        if df.empty:
            return

        for _, row in df.iterrows():
            try:
                symbol = str(row.get("MKSC_SHRN_ISCD", ""))
                if symbol not in self._symbols:
                    continue

                price = float(str(row.get("STCK_PRPR", "0")).replace(",", ""))
                change_pct = float(str(row.get("PRDY_CTRT", "0")).replace(",", ""))
                volume = int(str(row.get("CNTG_VOL", "0")).replace(",", ""))
                cum_volume = int(str(row.get("ACML_VOL", "0")).replace(",", ""))
                trade_time = str(row.get("STCK_CNTG_HOUR", ""))

                self._process_tick(
                    symbol=symbol,
                    price=price,
                    change_pct=change_pct,
                    tick_volume=volume,
                    cum_volume=cum_volume,
                    trade_time=trade_time,
                    raw_data=row.to_dict(),
                )
            except Exception as e:
                logger.warning("Error processing tick: %s", str(e))

    async def _process_ws_message(self, raw: str) -> None:
        """비동기 WebSocket 메시지 처리."""
        from shared.clients.kis.functions import kis_auth as ka
        from io import StringIO

        if raw[0] in ["0", "1"]:
            d1 = raw.split("|")
            if len(d1) < 4:
                return

            tr_id = d1[1]
            dm = ka.data_map.get(tr_id, {})
            d = d1[3]
            if dm.get("encrypt") == "Y":
                d = ka.aes_cbc_base64_dec(dm["key"], dm["iv"], d)

            columns = dm.get("columns", [])
            if not columns:
                return

            df = pd.read_csv(
                StringIO(d), header=None, sep="^", names=columns, dtype=object
            )

            for _, row in df.iterrows():
                symbol = str(row.get("MKSC_SHRN_ISCD", ""))
                if symbol not in self._symbols:
                    continue

                price = float(str(row.get("STCK_PRPR", "0")).replace(",", ""))
                change_pct = float(str(row.get("PRDY_CTRT", "0")).replace(",", ""))
                tick_vol = int(str(row.get("CNTG_VOL", "0")).replace(",", ""))
                cum_vol = int(str(row.get("ACML_VOL", "0")).replace(",", ""))
                trade_time = str(row.get("STCK_CNTG_HOUR", ""))

                self._process_tick(
                    symbol=symbol,
                    price=price,
                    change_pct=change_pct,
                    tick_volume=tick_vol,
                    cum_volume=cum_vol,
                    trade_time=trade_time,
                    raw_data=row.to_dict(),
                )
        else:
            rsp = ka.system_resp(raw)
            if rsp.isPingPong:
                logger.debug("PINGPONG received")
            elif rsp.isOk:
                ka.add_data_map(
                    tr_id=rsp.tr_id, encrypt=rsp.encrypt, key=rsp.ekey, iv=rsp.iv
                )

    def _process_tick(
        self,
        symbol: str,
        price: float,
        change_pct: float,
        tick_volume: int,
        cum_volume: int,
        trade_time: str,
        raw_data: dict,
    ) -> None:
        """개별 체결 틱을 처리하고 알림 조건을 확인한다."""
        cfg = self._symbols.get(symbol)
        if cfg is None:
            return

        # 당일 데이터 업데이트
        cfg.last_price = price
        cfg.today_volume = cum_volume
        if price > cfg.today_high:
            cfg.today_high = price
        if price < cfg.today_low:
            cfg.today_low = price
        if cfg.today_open == 0:
            cfg.today_open = price

        self._check_breakout(cfg, price, change_pct, cum_volume, raw_data)
        self._check_new_high(cfg, price, change_pct, cum_volume, raw_data)
        self._check_support_touch(cfg, price, change_pct, cum_volume, raw_data)
        self._check_volume_surge(cfg, price, change_pct, cum_volume, raw_data)
        self._check_price_change(cfg, price, change_pct, cum_volume, raw_data)
        self._check_target_price(cfg, price, change_pct, cum_volume, raw_data)

    # --------------------------------------------------------------
    # 알림 조건 체크
    # --------------------------------------------------------------

    def _check_breakout(self, cfg: SymbolMonitorConfig, price: float,
                        change_pct: float, vol: int, raw: dict) -> None:
        """저항선 돌파 체크."""
        if not cfg.breakout_alerted and cfg.resistance_price > 0 and price > cfg.resistance_price:
            self._emit_alert(Alert(
                alert_type=AlertType.BREAKOUT, symbol=cfg.symbol, name=cfg.name,
                message=f"저항선 {cfg.resistance_price:,.0f}원 돌파!",
                price=price, change_pct=change_pct, volume=vol, priority="high", data=raw,
            ))
            cfg.breakout_alerted = True

    def _check_new_high(self, cfg: SymbolMonitorConfig, price: float,
                        change_pct: float, vol: int, raw: dict) -> None:
        """52주 신고가 돌파 체크."""
        if not cfg.new_high_alerted and cfg.high_52w > 0 and price > cfg.high_52w:
            self._emit_alert(Alert(
                alert_type=AlertType.NEW_HIGH, symbol=cfg.symbol, name=cfg.name,
                message=f"52주 신고가 갱신! (이전: {cfg.high_52w:,.0f}원)",
                price=price, change_pct=change_pct, volume=vol, priority="high", data=raw,
            ))
            cfg.new_high_alerted = True

    def _check_support_touch(self, cfg: SymbolMonitorConfig, price: float,
                             change_pct: float, vol: int, raw: dict) -> None:
        """이평선 지지 구간 진입 체크."""
        if cfg.support_alerted:
            return
        support_range = self.config.support_touch_range_pct / 100
        for ma_name, ma_val in [("20일선", cfg.ma20), ("60일선", cfg.ma60)]:
            if ma_val > 0:
                lower = ma_val * (1 - support_range)
                upper = ma_val * (1 + support_range)
                if lower <= price <= upper:
                    self._emit_alert(Alert(
                        alert_type=AlertType.SUPPORT_TOUCH, symbol=cfg.symbol, name=cfg.name,
                        message=f"{ma_name}({ma_val:,.0f}원) 지지 구간 진입",
                        price=price, change_pct=change_pct, volume=vol, priority="medium",
                        data={"ma_name": ma_name, "ma_value": ma_val, **raw},
                    ))
                    cfg.support_alerted = True
                    break

    def _check_volume_surge(self, cfg: SymbolMonitorConfig, price: float,
                            change_pct: float, vol: int, raw: dict) -> None:
        """전일 대비 거래량 급증 체크 (오전 10시 전, 양봉)."""
        if cfg.volume_surge_alerted or cfg.prev_volume <= 0:
            return
        now = datetime.now().time()
        if now < self.config.volume_check_before:
            threshold = int(cfg.prev_volume * self.config.volume_surge_ratio)
            is_positive = price > cfg.today_open if cfg.today_open > 0 else True
            if vol >= threshold and is_positive:
                self._emit_alert(Alert(
                    alert_type=AlertType.VOLUME_SURGE, symbol=cfg.symbol, name=cfg.name,
                    message=(
                        f"거래량 급증! 전일의 {(vol / cfg.prev_volume * 100):.0f}% (10시 전 양봉)"
                    ),
                    price=price, change_pct=change_pct, volume=vol, priority="high",
                    data={"prev_volume": cfg.prev_volume, "today_volume": vol,
                          "volume_ratio": vol / cfg.prev_volume, **raw},
                ))
                cfg.volume_surge_alerted = True

    def _check_price_change(self, cfg: SymbolMonitorConfig, price: float,
                            change_pct: float, vol: int, raw: dict) -> None:
        """급등/급락 알림."""
        if abs(change_pct) >= self.config.price_change_threshold_pct:
            cooldown_key = f"{cfg.symbol}_{AlertType.PRICE_CHANGE.value}"
            if self._check_cooldown(cooldown_key):
                direction = "급등" if change_pct > 0 else "급락"
                self._emit_alert(Alert(
                    alert_type=AlertType.PRICE_CHANGE, symbol=cfg.symbol, name=cfg.name,
                    message=f"{direction} {change_pct:+.2f}%",
                    price=price, change_pct=change_pct, volume=vol,
                    priority="high" if abs(change_pct) >= 5 else "medium", data=raw,
                ))

    def _check_target_price(self, cfg: SymbolMonitorConfig, price: float,
                            change_pct: float, vol: int, raw: dict) -> None:
        """목표가 도달 알림."""
        if cfg.target_price > 0 and price >= cfg.target_price:
            cooldown_key = f"{cfg.symbol}_{AlertType.TARGET_REACHED.value}"
            if self._check_cooldown(cooldown_key):
                self._emit_alert(Alert(
                    alert_type=AlertType.TARGET_REACHED, symbol=cfg.symbol, name=cfg.name,
                    message=f"목표가 {cfg.target_price:,.0f}원 도달!",
                    price=price, change_pct=change_pct, volume=vol, priority="high", data=raw,
                ))

    # --------------------------------------------------------------
    # 알림 시스템
    # --------------------------------------------------------------

    def _emit_alert(self, alert: Alert) -> None:
        """알림을 발생시킨다."""
        self._alerts.append(alert)

        if alert.priority == "high":
            logger.warning("[ALERT] %s", str(alert))
        else:
            logger.info("[ALERT] %s", str(alert))

        if self._alert_callback:
            try:
                result = self._alert_callback(alert)
                if asyncio.iscoroutine(result):
                    try:
                        loop = asyncio.get_running_loop()
                        loop.create_task(result)
                    except RuntimeError:
                        asyncio.run(result)
            except Exception as e:
                logger.error("Alert callback failed: %s", str(e))

    def _check_cooldown(self, key: str) -> bool:
        """알림 쿨다운을 확인한다. True = 알림 가능."""
        now = datetime.now()
        last_alert_time = self._alert_history.get(key)

        if last_alert_time is None:
            self._alert_history[key] = now
            return True

        elapsed = (now - last_alert_time).total_seconds()
        if elapsed >= self.config.alert_cooldown_seconds:
            self._alert_history[key] = now
            return True

        return False

    # --------------------------------------------------------------
    # 기준 데이터 프리로드
    # --------------------------------------------------------------

    async def _preload_reference_data(self) -> None:
        """각 종목의 이동평균선, 전일 종가/거래량, 52주 고가를 사전 계산한다."""
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka
        from shared.indicators.moving_averages import calculate_sma
        import numpy as np

        logger.info("Preloading reference data for %d symbols...", len(self._symbols))

        for symbol, cfg in self._symbols.items():
            try:
                df = await asyncio.to_thread(
                    dsf.inquire_daily_price,
                    fid_cond_mrkt_div_code="J",
                    fid_input_iscd=symbol,
                    fid_input_date_1=(datetime.now() - pd.Timedelta(days=400)).strftime("%Y%m%d"),
                    fid_input_date_2=datetime.now().strftime("%Y%m%d"),
                    fid_period_div_code="D",
                    fid_org_adj_prc="0",
                )
                ka.smart_sleep()

                if df is None or df.empty:
                    logger.warning("No price data for %s", symbol)
                    continue

                df = df.iloc[::-1].reset_index(drop=True)

                close_col = next((c for c in df.columns if "stck_clpr" in c.lower()), None)
                high_col = next((c for c in df.columns if "stck_hgpr" in c.lower()), None)
                vol_col = next((c for c in df.columns if "acml_vol" in c.lower()), None)

                if close_col is None:
                    continue

                closes = pd.to_numeric(df[close_col], errors="coerce").dropna().values
                if len(closes) < 5:
                    continue

                if len(closes) >= 5:
                    cfg.ma5 = float(calculate_sma(closes, 5)[-1])
                if len(closes) >= 20:
                    cfg.ma20 = float(calculate_sma(closes, 20)[-1])
                if len(closes) >= 60:
                    cfg.ma60 = float(calculate_sma(closes, 60)[-1])
                if len(closes) >= 120:
                    cfg.ma120 = float(calculate_sma(closes, 120)[-1])

                cfg.prev_close = float(closes[-1])
                cfg.prev_high = float(closes[-1])

                if high_col:
                    highs = pd.to_numeric(df[high_col], errors="coerce").dropna().values
                    if len(highs) > 0:
                        cfg.prev_high = float(highs[-1])
                        recent_250 = highs[-250:] if len(highs) >= 250 else highs
                        cfg.high_52w = float(np.max(recent_250))

                if vol_col:
                    volumes = pd.to_numeric(df[vol_col], errors="coerce").dropna().values
                    if len(volumes) > 0:
                        cfg.prev_volume = int(volumes[-1])

                if high_col:
                    highs_20 = pd.to_numeric(df[high_col], errors="coerce").dropna().values[-20:]
                    if len(highs_20) > 0:
                        cfg.resistance_price = float(np.max(highs_20))

                cfg.support_price = cfg.ma20

                logger.debug(
                    "Preloaded %s: prev_close=%s, ma20=%s, ma60=%s, 52w_high=%s",
                    symbol, cfg.prev_close, cfg.ma20, cfg.ma60, cfg.high_52w,
                )

            except Exception as e:
                logger.warning("Failed to preload data for %s: %s", symbol, str(e))

        logger.info("Reference data preloading complete.")

    # --------------------------------------------------------------
    # Public API
    # --------------------------------------------------------------

    def get_alerts(self, limit: int = 50) -> list[Alert]:
        """최근 알림 리스트 반환."""
        return self._alerts[-limit:]

    def get_alerts_by_symbol(self, symbol: str) -> list[Alert]:
        """특정 종목 알림만 반환."""
        return [a for a in self._alerts if a.symbol == symbol]

    def get_status(self) -> dict:
        """모니터링 상태 요약."""
        return {
            "is_running": self._is_running,
            "symbol_count": len(self._symbols),
            "symbols": list(self._symbols.keys()),
            "total_alerts": len(self._alerts),
            "recent_alerts": [str(a) for a in self._alerts[-5:]],
        }

    def reset_daily_alerts(self) -> None:
        """매일 장 시작 전 알림 상태를 초기화한다."""
        for cfg in self._symbols.values():
            cfg.breakout_alerted = False
            cfg.support_alerted = False
            cfg.volume_surge_alerted = False
            cfg.new_high_alerted = False
            cfg.today_volume = 0
            cfg.today_high = 0.0
            cfg.today_low = float("inf")
            cfg.today_open = 0.0
        self._alert_history.clear()
        logger.info("Daily alert state reset complete.")

    def summary(self) -> str:
        """현재 모니터링 상태 요약 문자열."""
        lines = [
            f"=== 관심종목 감시 현황 ({datetime.now().strftime('%Y-%m-%d %H:%M')}) ===",
            f"상태: {'실행 중' if self._is_running else '중지'}",
            f"감시 종목: {len(self._symbols)}개",
            f"발생 알림: {len(self._alerts)}건",
            "",
        ]

        if self._alerts:
            lines.append("최근 알림:")
            for a in self._alerts[-10:]:
                lines.append(f"  {a}")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # KIS Additional Data for Monitoring (asking price, VI status)
    # ------------------------------------------------------------------

    async def fetch_asking_price(self, symbol: str) -> dict | None:
        """Fetch real-time asking price (호가) via KIS inquire_asking_price_exp_ccn."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.inquire_asking_price_exp_ccn, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS asking_price_exp_ccn failed for %s: %s", symbol, exc)
        return None

    async def fetch_vi_status(self, symbol: str) -> dict | None:
        """Fetch VI (Volatility Interruption) status via KIS inquire_vi_status."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.inquire_vi_status, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS vi_status failed for %s: %s", symbol, exc)
        return None
