"""
KIS WebSocket Bridge Worker
Consumes real-time market data from KIS WebSocket API and publishes to Redis Pub/Sub

Architecture:
1. Connect to KIS WebSocket API for real-time price data
2. Parse incoming tick data (price, volume, timestamp)
3. Publish structured messages to Redis channel "market_data"
4. WebSocket router subscribers receive data in real-time
"""
import asyncio
import json
from typing import Optional, Set, Dict, Any
from datetime import datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo
import websockets

from app.infrastructure.messaging import get_pubsub_manager
from shared.clients.kis.functions.kis_auth import KISWebSocket, open_map
from shared.clients.kis.functions import kis_auth as ka
from shared.clients.kis.functions import domestic_stock_functions_ws as ws_funcs
from shared.clients.kis.ws_registry import WS_REGISTRY, get_ws_function
from shared.core.config import settings
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class KISMarketDataBridge:
    """
    Bridge between KIS WebSocket API and internal Redis Pub/Sub system
    
    Features:
    - Subscribe to multiple symbols from KIS WebSocket
    - Parse real-time tick data (CCNL - 체결 data)
    - Normalize data format
    - Publish to Redis "market_data" channel
    - Automatic reconnection on failure
    - Graceful shutdown handling
    
    Usage:
        bridge = KISMarketDataBridge(symbols=["005930", "373220"])
        await bridge.start()
        # ... runs until stopped
        await bridge.stop()
    """
    
    def __init__(
        self,
        symbols: Optional[list[str]] = None,
        max_retries: int = 5,
        ws_categories: Optional[list[str]] = None,
    ):
        """
        Initialize KIS Market Data Bridge
        
        Args:
            symbols: List of stock codes to subscribe (e.g., ["005930", "373220"])
            max_retries: Maximum reconnection attempts (default 5 -- allow KIS server stale-state recovery)
            ws_categories: WS registry categories to subscribe
                           (default: ["domestic_stock"])
                           Available: domestic_stock, overseas_stock,
                           domestic_futureoption, overseas_futureoption,
                           elw, etf, bond
        """
        self.symbols: Set[str] = set(symbols or [])
        self.max_retries = max_retries
        self.ws_categories: list[str] = ws_categories or ["domestic_stock"]
        
        # Redis Pub/Sub manager
        self.pubsub_manager = get_pubsub_manager()
        
        # KIS WebSocket instance
        self.kis_ws: Optional[KISWebSocket] = None
        
        # Control flags
        self._is_running = False
        self._should_stop = False

        # Additional WS channel flags (disabled gracefully if not available)
        self._subscribe_asking_price = True
        self._subscribe_notice = True
        
        # Extra symbol sets for non-domestic markets
        self._overseas_symbols: Set[str] = set()
        self._futures_symbols: Set[str] = set()
        
        # Background task
        self._worker_task: Optional[asyncio.Task] = None
    
    @property
    def is_running(self) -> bool:
        """Check if bridge is currently running"""
        return self._is_running
    
    async def start(self) -> None:
        """
        Start the KIS WebSocket Bridge
        
        Raises:
            RuntimeError: If bridge is already running
        """
        if self._is_running:
            raise RuntimeError("KIS Bridge is already running")
        
        logger.info(
            "Starting KIS Market Data Bridge",
            symbols=list(self.symbols),
            symbol_count=len(self.symbols)
        )
        
        # Ensure Redis Pub/Sub is connected
        if not self.pubsub_manager.is_connected:
            await self.pubsub_manager.connect()
        
        # Reset stop flag
        self._should_stop = False
        
        # Start worker task
        self._worker_task = asyncio.create_task(self._run_bridge())
        
        logger.info("KIS Market Data Bridge started successfully")
    
    async def stop(self) -> None:
        """Stop the KIS WebSocket Bridge gracefully"""
        if not self._is_running:
            logger.warning("KIS Bridge is not running")
            return
        
        logger.info("Stopping KIS Market Data Bridge...")
        
        # Signal worker to stop
        self._should_stop = True
        
        # Wait for worker task to complete
        if self._worker_task and not self._worker_task.done():
            try:
                await asyncio.wait_for(self._worker_task, timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning("Worker task did not stop gracefully, cancelling")
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except asyncio.CancelledError:
                    pass
        
        self._is_running = False
        logger.info("KIS Market Data Bridge stopped")
    
    def add_symbol(self, symbol: str) -> None:
        """
        Add a symbol to subscription list (will be applied on next connection)
        
        Args:
            symbol: Stock code to add
        """
        self.symbols.add(symbol)
        logger.info(f"Added symbol to subscription: {symbol}")
    
    def remove_symbol(self, symbol: str) -> None:
        """
        Remove a symbol from subscription list
        
        Args:
            symbol: Stock code to remove
        """
        self.symbols.discard(symbol)
        logger.info(f"Removed symbol from subscription: {symbol}")

    def set_overseas_symbols(self, symbols: list[str]) -> None:
        """Set overseas stock symbols for WS subscription (e.g. AAPL, TSLA)."""
        self._overseas_symbols = set(symbols)
        logger.info("Overseas WS symbols updated", count=len(symbols))

    def set_futures_symbols(self, symbols: list[str]) -> None:
        """Set futures/option codes for WS subscription."""
        self._futures_symbols = set(symbols)
        logger.info("Futures WS symbols updated", count=len(symbols))

    def _subscribe_via_registry(self, env_dv: str) -> int:
        """Subscribe to all configured WS categories using ws_registry.

        Returns the total number of subscriptions registered.
        """
        count = 0

        for category in self.ws_categories:
            entries = WS_REGISTRY.get(category)
            if not entries:
                logger.warning("Unknown WS category: %s, skipping", category)
                continue

            if category == "domestic_stock":
                # 국내주식: symbols set 사용 — ccnl, asking_price, notice 등
                for symbol in self.symbols:
                    for name in ("ccnl_krx",):
                        func = entries.get(name, {}).get("func")
                        if func:
                            try:
                                KISWebSocket.subscribe(request=func, data=symbol, kwargs={"env_dv": env_dv})
                                count += 1
                            except Exception as exc:
                                logger.debug("WS subscribe %s/%s skipped: %s", category, name, exc)
                if self._subscribe_asking_price:
                    for symbol in self.symbols:
                        func = entries.get("asking_price_krx", {}).get("func")
                        if func:
                            try:
                                KISWebSocket.subscribe(request=func, data=symbol, kwargs={"env_dv": env_dv})
                                count += 1
                            except Exception as exc:
                                logger.debug("asking_price_krx subscribe skipped: %s", exc)
                                self._subscribe_asking_price = False
                                break
                if self._subscribe_notice:
                    func = entries.get("ccnl_notice", {}).get("func")
                    hts_id = ka.getTREnv().my_htsid or ""
                    if func and hts_id:
                        try:
                            KISWebSocket.subscribe(request=func, data=hts_id, kwargs={"env_dv": env_dv})
                            count += 1
                        except Exception as exc:
                            logger.debug("ccnl_notice subscribe skipped: %s", exc)
                            self._subscribe_notice = False
                    elif func and not hts_id:
                        logger.debug("ccnl_notice skipped: HTS ID not configured")
                        self._subscribe_notice = False

            elif category == "overseas_stock":
                for symbol in self._overseas_symbols:
                    for name in ("delayed_ccnl", "asking_price"):
                        func = entries.get(name, {}).get("func")
                        if func:
                            try:
                                KISWebSocket.subscribe(request=func, data=symbol, kwargs={"env_dv": env_dv})
                                count += 1
                            except Exception as exc:
                                logger.debug("WS subscribe %s/%s skipped: %s", category, name, exc)

            elif category in ("domestic_futureoption", "overseas_futureoption"):
                target_symbols = self._futures_symbols or set()
                for symbol in target_symbols:
                    # Subscribe to ccnl + asking (first two keys by convention)
                    for name, info in list(entries.items())[:2]:
                        func = info.get("func")
                        if func:
                            try:
                                KISWebSocket.subscribe(request=func, data=symbol, kwargs={"env_dv": env_dv})
                                count += 1
                            except Exception as exc:
                                logger.debug("WS subscribe %s/%s skipped: %s", category, name, exc)

            elif category in ("elw", "etf", "bond"):
                # symbol-based: use domestic symbols as fallback
                target = self.symbols
                for symbol in target:
                    first_entry = next(iter(entries.values()), None)
                    if first_entry:
                        func = first_entry.get("func")
                        if func:
                            try:
                                KISWebSocket.subscribe(request=func, data=symbol, kwargs={"env_dv": env_dv})
                                count += 1
                            except Exception as exc:
                                logger.debug("WS subscribe %s skipped: %s", category, exc)
                                break

        logger.info("WS registry subscriptions registered: %d across categories %s", count, self.ws_categories)
        return count
    
    @staticmethod
    def _is_market_hours() -> bool:
        """Check if KRX market is currently open (Mon-Fri 08:50-15:35 KST, with buffer)."""
        now_kst = datetime.now(ZoneInfo("Asia/Seoul"))
        if now_kst.weekday() >= 5:  # Saturday=5, Sunday=6
            return False
        return time(8, 50) <= now_kst.time() <= time(15, 35)
    
    @staticmethod
    def _seconds_until_market_open() -> float:
        """Return seconds until next market open (08:50 KST next weekday)."""
        kst = ZoneInfo("Asia/Seoul")
        now = datetime.now(kst)
        # Next potential open: today 08:50 or tomorrow
        target = now.replace(hour=8, minute=50, second=0, microsecond=0)
        if now >= target:
            target += timedelta(days=1)
        # Skip weekends
        while target.weekday() >= 5:
            target += timedelta(days=1)
        return (target - now).total_seconds()

    async def _run_bridge(self) -> None:
        """
        Main worker loop: Connect to KIS WebSocket and process messages
        """
        self._is_running = True
        retry_count = 0
        
        # Skip WebSocket connection if KIS API keys are not configured
        kis_app_key = getattr(settings, 'kis_app_key', '') or ''
        if not kis_app_key or kis_app_key.startswith('your_'):
            logger.warning(
                "KIS API key not configured (placeholder detected). "
                "Skipping WebSocket connection. Set KIS_APP_KEY in .env to enable real-time data."
            )
            self._is_running = False
            return

        # Allow disabling the bridge (e.g. for E2E testing stability)
        import os
        if os.environ.get("DISABLE_KIS_WEBSOCKET", "").lower() in ("1", "true", "yes"):
            logger.info("KIS WebSocket disabled via DISABLE_KIS_WEBSOCKET env var")
            self._is_running = False
            return
        
        # Initialize KIS authentication before connecting to WebSocket
        max_auth_retries = 2
        for auth_attempt in range(1, max_auth_retries + 1):
            try:
                logger.info("Initializing KIS authentication... (attempt %d/%d)", auth_attempt, max_auth_retries)
                # Determine trading mode from settings (local / paper / real)
                kis_mode = getattr(settings, 'kis_mode', 'local')
                if kis_mode == "local":
                    logger.info("KIS mode is 'local' -- skipping WebSocket connection")
                    self._is_running = False
                    return

                svr = "prod" if kis_mode == "real" else "vps"
                
                # Skip REST auth if already initialized by lifecycle
                existing_token = ka.getTREnv().my_token
                if existing_token:
                    logger.info("KIS REST auth already initialized, skipping")
                else:
                    await asyncio.to_thread(ka.auth, svr=svr)
                    logger.info(f"KIS REST authentication initialized (mode: {svr})")
                
                # Get WebSocket approval_key (required for WS connection, separate from REST token)
                await asyncio.to_thread(ka.auth_ws, svr=svr)
                logger.info("KIS WebSocket approval_key obtained")
                
                # Validate that WebSocket URL was properly configured after auth
                ws_url = ka.getTREnv().my_url_ws
                if not ws_url or not ws_url.startswith(('ws://', 'wss://')):
                    raise RuntimeError(
                        f"KIS WebSocket URL not properly configured after auth: '{ws_url}'. "
                        "Check KIS API credentials and kis_devlp.yaml."
                    )
                break  # Auth succeeded
            except asyncio.CancelledError:
                logger.info("KIS auth cancelled")
                self._is_running = False
                return
            except Exception as e:
                error_str = str(e)
                if "403" in error_str and auth_attempt < max_auth_retries:
                    # Paper trading rate limit: 1 token/min -- wait and retry
                    logger.warning(
                        "KIS auth returned 403 (rate limit). Waiting 65s before retry... (attempt %d/%d)",
                        auth_attempt, max_auth_retries,
                    )
                    await asyncio.sleep(65)
                    continue
                logger.error(
                    "Failed to initialize KIS authentication",
                    error=error_str,
                    exc_info=True
                )
                logger.warning(
                    "KIS WebSocket connection disabled due to auth failure. "
                    "Real-time market data will not be available."
                )
                self._is_running = False
                return
        
        # Determine env_dv for WebSocket subscription based on trading mode
        env_dv = settings.kis_env_dv or "demo"
        
        while not self._should_stop and retry_count < self.max_retries:
            try:
                # Wait for market hours -- no point connecting outside KRX trading time
                if not self._is_market_hours():
                    wait_secs = self._seconds_until_market_open()
                    logger.info(
                        "KRX market is closed. Sleeping %.0f seconds until next open (08:50 KST).",
                        wait_secs,
                    )
                    # Sleep in short intervals so we can respond to stop signals
                    while wait_secs > 0 and not self._should_stop:
                        chunk = min(wait_secs, 60)
                        await asyncio.sleep(chunk)
                        wait_secs -= chunk
                    if self._should_stop:
                        break
                
                logger.info(
                    f"Connecting to KIS WebSocket (attempt {retry_count + 1}/{self.max_retries})"
                )
                
                # Clear global open_map to prevent duplicate accumulation on reconnect
                open_map.clear()
                
                # Create KIS WebSocket instance
                self.kis_ws = KISWebSocket(
                    api_url="/tryitout/H0STCNT0",  # Real-time price WebSocket endpoint
                    max_retries=1  # Handle retries at bridge level
                )
                
                # Set callback for received data
                self.kis_ws.on_result = self._handle_kis_data
                self.kis_ws.result_all_data = True  # Process system messages too (e.g. invalid approval)
                
                # Subscribe to all configured WS categories via registry
                self._subscribe_via_registry(env_dv)
                
                # Track whether __runner actually processed any data
                _received_data_before = self.kis_ws.retry_count
                
                # Start KIS WebSocket runner
                await self.kis_ws._KISWebSocket__runner()
                
                # __runner exits normally even on ConnectionClosedError (catches internally).
                # Only reset retry_count if the runner actually stayed connected
                # (retry_count inside KISWebSocket resets to 0 on successful connection).
                if self.kis_ws.retry_count > 0:
                    # Runner exited because of connection failure, NOT success
                    retry_count += 1
                    delay = max(10, min(2 ** (retry_count + 2), 60))  # min 10s backoff for KIS server stale-connection recovery
                    logger.warning(
                        "KIS WebSocket disconnected (attempt %d/%d). Retrying in %ds...",
                        retry_count, self.max_retries, delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    # Connection was closed cleanly (e.g. ConnectionClosedOK) -- retry immediately
                    retry_count = 0

            except asyncio.CancelledError:
                logger.info("KIS WebSocket bridge task cancelled")
                break
            
            except Exception as e:
                logger.error(
                    f"KIS WebSocket connection error",
                    error=str(e),
                    retry_count=retry_count,
                    exc_info=True
                )
                
                retry_count += 1
                
                if retry_count < self.max_retries:
                    # Exponential backoff
                    delay = min(2 ** retry_count, 60)
                    logger.info(f"Retrying in {delay} seconds...")
                    await asyncio.sleep(delay)
                else:
                    logger.critical("Max retries reached, stopping KIS Bridge")
                    break
        
        if retry_count >= self.max_retries:
            logger.warning(
                "KIS WebSocket bridge disabled after %d failed attempts. "
                "Real-time price data will not be available. "
                "Restart the backend to try again.",
                retry_count,
            )
        self._is_running = False
    
    async def _handle_kis_data(
        self,
        ws: websockets.ClientConnection,
        tr_id: str,
        df: Any,  # pandas.DataFrame
        meta: Dict[str, Any]
    ) -> None:
        """
        Callback handler for KIS WebSocket data
        
        Handles both 체결(trade) and 호가(orderbook) data types:
        - H0STCNT0: 실시간 체결가 (ccnl_krx)
        - H0STASP0: 실시간 호가 (asking_price_krx)
        
        Args:
            ws: WebSocket connection
            tr_id: Transaction ID (e.g., H0STCNT0, H0STASP0)
            df: DataFrame containing market data
            meta: Metadata about the data structure
        """
        try:
            if df is None or df.empty:
                return
            
            # Parse first row (real-time data usually comes as single rows)
            row = df.iloc[0] if len(df) > 0 else None
            if row is None:
                return
            
            if tr_id == "H0STASP0":
                # 호가 (orderbook) data
                symbol = row.get("MKSC_SHRN_ISCD", "")
                if not symbol:
                    return
                
                asks = []
                bids = []
                for i in range(1, 11):
                    ask_price = float(row.get(f"ASKP{i}", 0) or 0)
                    ask_vol = int(row.get(f"ASKP_RSQN{i}", 0) or 0)
                    bid_price = float(row.get(f"BIDP{i}", 0) or 0)
                    bid_vol = int(row.get(f"BIDP_RSQN{i}", 0) or 0)
                    if ask_price > 0:
                        asks.append([ask_price, ask_vol])
                    if bid_price > 0:
                        bids.append([bid_price, bid_vol])
                
                message = {
                    "type": "orderbook",
                    "symbol": symbol,
                    "asks": asks,
                    "bids": bids,
                    "timestamp": datetime.now(KST).isoformat(),
                    "tr_id": tr_id,
                    "source": "kis_websocket"
                }
                
                await self.pubsub_manager.publish(
                    channel="market_data",
                    message=message
                )
                
                logger.debug(
                    "Published orderbook data to Redis",
                    symbol=symbol,
                    asks_count=len(asks),
                    bids_count=len(bids)
                )

            elif tr_id in ("HDFSCNT0", "HDFSASP0", "HDFSASP1"):
                # 해외주식 실시간 데이터
                symbol = row.get("SYMB", "") or row.get("RSYM", "")
                price = float(row.get("LAST", 0) or row.get("RECV", 0) or 0)
                change = float(row.get("DIFF", 0) or 0)
                volume = int(row.get("TVOL", 0) or 0)

                if not symbol or price <= 0:
                    return

                prev_close = price - change
                change_percent = (change / prev_close * 100) if prev_close > 0 else 0.0

                message = {
                    "type": "overseas_price",
                    "symbol": symbol,
                    "price": price,
                    "change": change,
                    "changePercent": round(change_percent, 2),
                    "volume": volume,
                    "timestamp": datetime.now(KST).isoformat(),
                    "tr_id": tr_id,
                    "source": "kis_websocket",
                }

                await self.pubsub_manager.publish(channel="market_data", message=message)
                logger.debug("Published overseas data to Redis", symbol=symbol, price=price)

            elif tr_id.startswith(("H0IF", "H0IO", "H0SF", "H0SO", "H0CF", "H0NF", "H0NO", "HDFFF")):
                # 선물옵션 실시간 데이터 (국내 + 해외)
                symbol = (
                    row.get("MKSC_SHRN_ISCD", "")
                    or row.get("SHRN_ISCD", "")
                    or row.get("SYMB", "")
                )
                price = float(row.get("STCK_PRPR", 0) or row.get("FUOP_PRPR", 0) or row.get("LAST", 0) or 0)
                volume = int(row.get("CNTG_VOL", 0) or row.get("TVOL", 0) or 0)

                if not symbol:
                    return

                message = {
                    "type": "futures_option",
                    "symbol": symbol,
                    "price": price,
                    "volume": volume,
                    "timestamp": datetime.now(KST).isoformat(),
                    "tr_id": tr_id,
                    "source": "kis_websocket",
                }

                await self.pubsub_manager.publish(channel="market_data", message=message)
                logger.debug("Published futures/option data to Redis", symbol=symbol, tr_id=tr_id)

            else:
                # 체결 (trade/price) data — H0STCNT0 and others (domestic stock, ELW, ETF, bond)
                symbol = row.get("MKSC_SHRN_ISCD", "")
                price = float(row.get("STCK_PRPR", 0) or 0)
                change = float(row.get("PRDY_VRSS", 0) or 0)
                volume = int(row.get("CNTG_VOL", 0) or 0)
                
                if not symbol or price <= 0:
                    return
                
                # Calculate change percent
                prev_close = price - change
                change_percent = (change / prev_close * 100) if prev_close > 0 else 0.0
                
                message = {
                    "symbol": symbol,
                    "price": price,
                    "change": change,
                    "changePercent": round(change_percent, 2),
                    "volume": volume,
                    "timestamp": datetime.now(KST).isoformat(),
                    "tr_id": tr_id,
                    "source": "kis_websocket"
                }
                
                await self.pubsub_manager.publish(
                    channel="market_data",
                    message=message
                )
                
                logger.debug(
                    "Published market data to Redis",
                    symbol=symbol,
                    price=price,
                    volume=volume
                )
        
        except Exception as e:
            error_str = str(e)
            if "REDIS_NOT_CONNECTED" in error_str or "Not connected to Redis" in error_str:
                if not getattr(self, '_redis_error_logged', False):
                    logger.warning("Redis not connected — KIS data publish paused until reconnect")
                    self._redis_error_logged = True
            else:
                self._redis_error_logged = False
                logger.error(
                    "Error processing KIS data",
                    tr_id=tr_id,
                    error=error_str,
                    exc_info=True
                )


# ============================================================================
# SINGLETON INSTANCE & LIFECYCLE MANAGEMENT
# ============================================================================

_bridge_instance: Optional[KISMarketDataBridge] = None


def get_kis_bridge() -> KISMarketDataBridge:
    """
    Get singleton KIS Bridge instance
    
    Returns:
        KISMarketDataBridge instance
    """
    global _bridge_instance
    
    if _bridge_instance is None:
        # Load symbols from DB (all tradable non-index stocks)
        default_symbols = _load_watchlist_symbols()
        _bridge_instance = KISMarketDataBridge(symbols=default_symbols)
    
    return _bridge_instance


def _load_watchlist_symbols() -> list[str]:
    """
    Load tradable stock symbols from the DB for WebSocket subscription.
    Falls back to hardcoded defaults if DB is unavailable.

    KIS WebSocket allows max 40 subscriptions. When more stocks exist,
    we prioritise by market_cap (descending) so the most liquid stocks
    are always monitored in real-time.
    """
    _MAX_WS_SYMBOLS = 40

    try:
        from shared.database.sync_session import DatabaseConnectionManager
        db = DatabaseConnectionManager()
        conn = db.connect()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT symbol FROM stocks "
            "WHERE stock_type != 'INDEX' AND is_tradable = true "
            "ORDER BY market_cap DESC NULLS LAST, current_price DESC NULLS LAST "
            "LIMIT %s",
            (_MAX_WS_SYMBOLS,),
        )
        symbols = [row[0] for row in cursor.fetchall()]
        db.close()
        if symbols:
            logger.info(
                "Loaded %d symbols from DB for KIS WebSocket bridge (max %d)",
                len(symbols), _MAX_WS_SYMBOLS,
            )
            return symbols
    except Exception as exc:
        logger.warning("Failed to load symbols from DB: %s -- using defaults", exc)

    # Fallback: hardcoded top Korean stocks
    return [
        "005930", "000660", "373220", "005380", "035720",
        "051910", "006400", "035420", "068270", "105560",
    ]


async def start_kis_bridge() -> None:
    """
    Start KIS Bridge on application startup
    
    Usage in main.py:
        @app.on_event("startup")
        async def startup():
            await start_kis_bridge()
    """
    bridge = get_kis_bridge()
    await bridge.start()
    logger.info("KIS Market Data Bridge startup complete")


async def stop_kis_bridge() -> None:
    """
    Stop KIS Bridge on application shutdown
    
    Usage in main.py:
        @app.on_event("shutdown")
        async def shutdown():
            await stop_kis_bridge()
    """
    bridge = get_kis_bridge()
    await bridge.stop()
    logger.info("KIS Market Data Bridge shutdown complete")
