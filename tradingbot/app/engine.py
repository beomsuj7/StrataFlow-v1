"""
Trading Engine -- Orchestration layer
=====================================

Ties together PaperTradingEngine + TradingJournal + MACrossStrategy
+ KillSwitchManager into a single runnable engine with start/stop
lifecycle that actually evaluates signals and places paper trades.

Architecture:
    TradingEngine
    ├-- PaperTradingEngine  (virtual account, orders, positions)
    ├-- TradingJournal      (automatic trade logging)
    ├-- MACrossStrategy     (Golden/Death Cross signal generator)
    ├-- KillSwitchManager   (daily-loss limit guardrail)
    └-- asyncio.Task        (background trading loop)
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import numpy as np

from shared.core.logger import get_logger
from shared.clients.price_provider import PriceProvider, PriceResult
from shared.core.resilience.trading_lock import TradingLock
from shared.analysis.ensemble_scoring import EnsembleScoringEngine, EnsembleScore
from shared.analysis.news_anomaly_detector import NewsAnomalyDetector
from shared.execution.router import SmartOrderRouter
from shared.risk.rules import (
    RiskManager as SharedRiskManager,
    DailyDrawdownRule,
    SectorExposureRule,
    PositionConcentrationRule,
    CorrelationRiskRule,
    VolatilityScalingRule,
)
from shared.core.timezone import KST

from tradingbot.app.journal import TradingJournal
from tradingbot.app.paper_trading.engine import PaperTradingEngine
from tradingbot.app.repositories.paper_trade_repository import PaperTradeRepository
from tradingbot.app.strategies.ma_cross_strategy import (
    MACrossStrategy,
    MACrossConfig,
    SignalType,
)
from tradingbot.app.services.kill_switch import (
    KillSwitchManager,
    KillSwitchConfig,
    KillSwitchStatus,
)

logger = get_logger(__name__)

# Minimum bars before the strategy can evaluate a crossover
_WARMUP_BARS = 21  # long_window (20) + 1


class TradingEngine:
    """
    Main trading engine that orchestrates all components.

    Lifecycle:
        engine = TradingEngine(...)
        await engine.start()   # launches background trading loop
        ...
        await engine.stop()    # graceful shutdown
    """

    def __init__(
        self,
        strategy_name: str,
        symbols: List[str],
        initial_capital: Decimal = Decimal("10_000_000"),
        *,
        dry_run: bool = False,  # deprecated, ignored -- kept for backward compat
    ) -> None:
        self.strategy_name = strategy_name
        self.symbols = list(symbols)
        self.initial_capital = initial_capital

        # Core components
        # Reuse existing paper trading account from DB if available
        account_id = self._find_existing_account_id()
        if not account_id:
            account_id = str(uuid.uuid4())

        # Paper trade DB persistence (optional -- fail-open)
        self._paper_session = None
        paper_repo = None
        try:
            from shared.database.session import get_session_factory
            self._paper_session_factory = get_session_factory()
            self._paper_session = self._paper_session_factory()
            paper_repo = PaperTradeRepository(self._paper_session)
            logger.info("PaperTradeRepository initialised -- trades will be persisted to DB")
        except Exception as exc:
            logger.warning("Could not initialise PaperTradeRepository: %s -- in-memory only", exc)

        self.paper_trading = PaperTradingEngine(
            account_id=account_id,
            initial_balance=initial_capital,
            repository=paper_repo,
        )

        # Journal with DB + JSONL persistence
        try:
            from shared.database.sync_session import get_sync_sqlalchemy_sessionmaker
            journal_storage = get_sync_sqlalchemy_sessionmaker()
        except Exception as exc:
            logger.warning("Could not initialise journal DB storage: %s -- falling back to in-memory only", exc)
            journal_storage = None
        self.journal = TradingJournal(storage_backend=journal_storage)

        # Strategy
        self.strategy = MACrossStrategy(
            MACrossConfig(short_window=5, long_window=20, ma_type="SMA"),
        )

        # Risk management -- daily loss limit = 3 % of capital
        self.kill_switch = KillSwitchManager(
            config=KillSwitchConfig(
                daily_loss_limit=float(initial_capital) * 0.03,
                daily_loss_limit_percentage=3.0,
            ),
            account_balance=initial_capital,
            close_all_positions_func=self._close_all_positions,
            cancel_all_orders_func=self._cancel_all_orders,
        )

        # Price history stores (symbol -> rolling ndarray of close prices)
        self._price_history: Dict[str, List[float]] = {
            s: [] for s in self.symbols
        }
        self._MAX_HISTORY = 200  # max bars to keep per symbol

        # Lifecycle state
        self._running = False
        self._stop_event = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._started_at: Optional[datetime] = None
        self._cycle_count = 0

        # KIS API availability tracking
        self._kis_auth_ok = False
        self._kis_consecutive_failures = 0
        self._kis_cooldown_until: Optional[datetime] = None
        self._KIS_FAILURE_THRESHOLD = 3  # go into cooldown after N consecutive failures
        self._KIS_COOLDOWN_SECONDS = 300  # 5 minutes cooldown before retrying KIS
        self._KIS_REAUTH_INTERVAL = 300  # re-attempt auth every 5 min
        self._last_auth_attempt: Optional[datetime] = None

        # KIS account cash tracking (prevents buying beyond available funds)
        self._kis_available_cash: Optional[float] = None
        self._kis_cash_last_checked: float = 0.0
        self._KIS_CASH_CHECK_INTERVAL = 120.0  # refresh every 2 minutes

        # Unified price provider (KIS -> LS -> Naver fallback)
        self._price_provider = PriceProvider(max_staleness_sec=300.0)

        # Global trading lock (Redis-based, shared across services)
        self._trading_lock = TradingLock()
        self._global_lock_active = False
        import time as _time
        self._last_lock_check_ts = _time.monotonic()

        # Smart order router -- algo selection for large orders
        self._order_router = SmartOrderRouter()

        # Sentiment / recommendation cache (populated from crawler pipeline DB)
        self._sentiment_cache: Dict[str, float] = {}  # symbol -> positive_prob
        self._recommendation_scores: Dict[str, float] = {}  # symbol -> total_score
        self._sentiment_cache_ts: Optional[datetime] = None
        self._SENTIMENT_CACHE_TTL = 3600  # refresh every 1 hour

        # KIS signal cache (investor/volume power per symbol)
        self._kis_signal_cache: Dict[str, Dict[str, Any]] = {}
        self._kis_signal_cache_ts: Optional[datetime] = None
        self._KIS_SIGNAL_CACHE_TTL = 300  # refresh every 5 min

        # Shared risk manager -- pluggable rule engine (pre-trade gating)
        self._shared_risk = SharedRiskManager(strict_mode=True)
        self._shared_risk.add_rule(DailyDrawdownRule(max_daily_loss_pct=3.0))
        self._shared_risk.add_rule(PositionConcentrationRule(max_position_pct=20.0))
        self._shared_risk.add_rule(SectorExposureRule(max_sector_pct=30.0))
        self._corr_rule = CorrelationRiskRule(max_correlation=0.85)
        self._shared_risk.add_rule(self._corr_rule)
        self._vol_rule = VolatilityScalingRule()
        self._shared_risk.add_rule(self._vol_rule)

        # Ensemble scoring engine (ML + TimeSeries + Anomaly + TA + 수급 + 감성)
        self._ensemble_engine = EnsembleScoringEngine()
        self._ensemble_cache: Dict[str, EnsembleScore] = {}  # symbol -> latest score
        self._ensemble_cache_ts: Optional[datetime] = None
        self._ENSEMBLE_CACHE_TTL = 1800  # refresh every 30 min

        # News anomaly detector
        self._anomaly_detector = NewsAnomalyDetector(use_isolation_forest=False)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @staticmethod
    def _find_existing_account_id() -> Optional[str]:
        """Find an existing paper trading account UUID from DB (sync, for __init__)."""
        try:
            import psycopg2
            from shared.core.config import settings
            conn = psycopg2.connect(settings.database_url)
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT account_number FROM accounts "
                        "WHERE broker='PAPER' AND is_active=true "
                        "ORDER BY updated_at DESC NULLS LAST LIMIT 1"
                    )
                    row = cur.fetchone()
                    if row:
                        logger.info("Reusing existing paper account: %s", row[0])
                        return row[0]
            finally:
                conn.close()
        except Exception as exc:
            logger.warning("Could not lookup existing paper account: %s", exc)
        return None

    async def start(self) -> None:
        """Start the background trading loop."""
        if self._running:
            raise RuntimeError("Engine is already running")

        # ---  KIS API auth 초기화  ---
        await self._try_kis_auth()

        # Restore positions/account from DB, then persist account
        if self.paper_trading.repository is not None:
            try:
                restored = await self.paper_trading.restore_from_db()
                if restored:
                    logger.info("Restored %d positions from previous session", restored)
            except Exception as exc:
                logger.warning("Failed to restore from DB: %s", exc)

            try:
                await self.paper_trading.repository.save_account(self.paper_trading.account)
                logger.info("Paper account persisted to DB: %s", self.paper_trading.account_id)
            except Exception as exc:
                logger.warning("Failed to persist paper account: %s -- snapshots may fail", exc)

        # --- Auto-load symbols from DB when none specified via CLI ---
        if not self.symbols:
            try:
                from sqlalchemy import text as sa_text
                from shared.database.session import get_session_factory
                _sf = get_session_factory()
                async with _sf() as _sess:
                    rows = (await _sess.execute(
                        sa_text("SELECT symbol FROM stocks WHERE is_tradable = true AND stock_type = 'COMMON' ORDER BY symbol")
                    )).fetchall()
                    if rows:
                        self.symbols = [r[0] for r in rows]
                        self._price_history = {s: [] for s in self.symbols}
                        logger.info(
                            "Auto-loaded %d symbol(s) from DB: %s",
                            len(self.symbols),
                            ", ".join(self.symbols[:5]) + ("..." if len(self.symbols) > 5 else ""),
                        )
                    else:
                        logger.warning("No active symbols found in DB -- trading loop will be idle")
            except Exception as exc:
                logger.warning("Failed to auto-load symbols from DB: %s", exc)

        self._running = True
        self._stop_event.clear()
        self._started_at = datetime.now(KST)

        # --- Bootstrap strategy record in DB for auto-recovery ---
        try:
            from sqlalchemy import text as sa_text
            from shared.database.session import get_session_factory
            _sf = get_session_factory()
            async with _sf() as _sess:
                # Check if ACTIVE strategy already exists
                existing = (await _sess.execute(sa_text(
                    "SELECT id FROM strategies WHERE strategy_type = :stype AND status = 'ACTIVE' LIMIT 1"
                ), {"stype": self.strategy_name})).fetchone()

                if not existing:
                    acct_row = (await _sess.execute(sa_text(
                        "SELECT id FROM accounts LIMIT 1"
                    ))).fetchone()
                    acct_id = acct_row[0] if acct_row else None
                    symbols_json = json.dumps(self.symbols[:100]) if self.symbols else "[]"
                    import uuid as _uuid_mod
                    strat_uuid = str(_uuid_mod.uuid4())
                    await _sess.execute(sa_text("""
                        INSERT INTO strategies (
                            uuid, strategy_type, name, status, is_enabled,
                            account_id, symbols, created_at, updated_at
                        ) VALUES (
                            :uuid, :stype, :sname, 'ACTIVE', true,
                            :acct_id, CAST(:symbols AS json), NOW(), NOW()
                        )
                    """), {
                        "uuid": strat_uuid,
                        "stype": self.strategy_name,
                        "sname": self.strategy_name,
                        "acct_id": acct_id,
                        "symbols": symbols_json,
                    })
                else:
                    # Reactivate if it was stopped
                    await _sess.execute(sa_text("""
                        UPDATE strategies
                        SET status = 'ACTIVE', is_enabled = true, updated_at = NOW()
                        WHERE strategy_type = :stype AND status != 'ACTIVE'
                    """), {"stype": self.strategy_name})
                await _sess.commit()
                logger.info("Strategy record bootstrapped: %s", self.strategy_name)
        except Exception as exc:
            logger.warning("Failed to bootstrap strategy record: %s", exc)

        self._task = asyncio.create_task(self._run_loop())

        logger.info(
            "TradingEngine started",
            strategy=self.strategy_name,
            symbols=self.symbols,
            capital=str(self.initial_capital),
        )

    async def stop(self) -> None:
        """Graceful stop -- waits for current cycle to finish."""
        if not self._running:
            return

        logger.info("TradingEngine stopping …")
        self._stop_event.set()

        if self._task and not self._task.done():
            try:
                await asyncio.wait_for(self._task, timeout=10.0)
            except asyncio.TimeoutError:
                self._task.cancel()
                logger.warning("Trading loop cancelled after timeout")

        self._running = False

        # Final persistence flush before shutdown
        try:
            remaining = await self.paper_trading.flush_persistence()
            if remaining:
                logger.info("Flushed %d persistence tasks at shutdown", remaining)
        except Exception as exc:
            logger.warning("Failed to flush persistence at shutdown: %s", exc)

        # Close async DB session if we own it
        if self._paper_session is not None:
            try:
                await self._paper_session.close()
            except Exception:
                pass

        logger.info(
            "TradingEngine stopped",
            cycles=self._cycle_count,
        )

    async def _try_kis_auth(self) -> bool:
        """Attempt KIS API authentication. Returns True if successful."""
        self._last_auth_attempt = datetime.now(KST)
        try:
            from shared.clients.kis.functions import kis_auth as ka
            import os

            kis_mode = os.getenv("KIS_MODE", os.getenv("KIS_IS_REAL", "local"))
            if kis_mode.lower() in ("true", "1", "yes"):
                kis_mode = "real"
            elif kis_mode.lower() in ("false", "0", "no"):
                kis_mode = "paper"
            if kis_mode == "local":
                logger.info("KIS mode is 'local' -- skipping KIS auth")
                return False
            svr = "prod" if kis_mode == "real" else "vps"
            ka.auth(svr=svr)
            self._kis_auth_ok = True
            self._kis_consecutive_failures = 0
            self._kis_cooldown_until = None
            logger.info(
                "KIS API auth initialised (svr=%s, paper=%s)",
                svr, ka.isPaperTrading(),
            )
            return True
        except Exception as exc:
            self._kis_auth_ok = False
            logger.warning(
                "KIS API auth failed -- will retry in %ds: %s",
                self._KIS_REAUTH_INTERVAL, exc,
            )
            return False

    def _is_kis_available(self) -> bool:
        """Check if KIS API is available (not in cooldown)."""
        if not self._kis_auth_ok:
            return False
        if self._kis_cooldown_until and datetime.now(KST) < self._kis_cooldown_until:
            return False
        return True

    def _enter_kis_cooldown(self) -> None:
        """Put KIS API into cooldown after repeated failures."""
        from datetime import timedelta
        self._kis_cooldown_until = datetime.now(KST) + \
            timedelta(seconds=self._KIS_COOLDOWN_SECONDS)
        logger.warning(
            "KIS API entered cooldown for %ds after %d consecutive failures",
            self._KIS_COOLDOWN_SECONDS, self._kis_consecutive_failures,
        )

    async def _probe_kis_recovery(self) -> None:
        """Send a single lightweight KIS API call to test if rate limit has cleared.

        If successful, unlock trading. This prevents the bot from staying
        locked for the full TTL when the rate limit is only transient.
        """
        try:
            from shared.clients.kis.client import KISAPIClient
            from shared.clients.kis.endpoints.stock import StockEndpoints

            # Use a well-known liquid stock for the probe
            probe_symbol = "005930"  # Samsung Electronics
            async with KISAPIClient() as client:
                stock_ep = StockEndpoints(client)
                await stock_ep.get_investor(probe_symbol)

            # If we get here, KIS is back!
            logger.info("KIS recovery probe succeeded -- unlocking trading")
            await self._trading_lock.unlock(unlocked_by="recovery_probe")
            self._global_lock_active = False
            self._kis_consecutive_failures = 0
            self._kis_cooldown_until = None
        except Exception as exc:
            logger.debug("KIS recovery probe failed (still down): %s", exc)

    # ------------------------------------------------------------------
    # Sentiment data from crawler pipeline
    # ------------------------------------------------------------------

    async def _refresh_sentiment_cache(self) -> None:
        """Load today's recommendation scores and update monitoring symbols."""
        now = datetime.now(KST)
        if (
            self._sentiment_cache_ts
            and (now - self._sentiment_cache_ts).total_seconds() < self._SENTIMENT_CACHE_TTL
        ):
            return  # cache still fresh

        try:
            from sqlalchemy import text as sa_text
            from shared.database.session import get_session_factory
            sf = get_session_factory()
            async with sf() as sess:
                # Try today first, fall back to most recent run_date
                rows = (await sess.execute(sa_text(
                    "SELECT symbol, total_score, positive_prob "
                    "FROM stock_recommendations "
                    "WHERE run_date = (SELECT MAX(run_date) FROM stock_recommendations) "
                    "ORDER BY total_score DESC LIMIT 30"
                ))).fetchall()

                self._sentiment_cache.clear()
                self._recommendation_scores: Dict[str, float] = {}
                for r in rows:
                    sym = r[0]
                    total_score = float(r[1]) if r[1] is not None else 0.0
                    prob = float(r[2]) if r[2] is not None else 0.5
                    self._sentiment_cache[sym] = prob
                    self._recommendation_scores[sym] = total_score
                self._sentiment_cache_ts = now

                # Auto-update monitoring symbols from recommendations
                if self._sentiment_cache:
                    new_symbols = [
                        sym for sym in self._sentiment_cache
                        if sym not in self.symbols
                    ]
                    if new_symbols:
                        self.symbols.extend(new_symbols)
                        for s in new_symbols:
                            if s not in self._price_history:
                                self._price_history[s] = []
                        logger.info(
                            "Added %d recommended symbols to monitoring: %s",
                            len(new_symbols),
                            new_symbols[:10],
                        )
                    logger.info(
                        "Refreshed sentiment cache: %d symbols (top: %s)",
                        len(self._sentiment_cache),
                        list(self._sentiment_cache.keys())[:5],
                    )
        except Exception as exc:
            logger.debug("Sentiment cache refresh failed (non-critical): %s", exc)

    def _get_sentiment_multiplier(self, symbol: str) -> float:
        """Return a position-sizing multiplier based on sentiment score.

        Returns 1.0 (neutral) when no data is available.
        - positive_prob >= 0.85 -> 1.5x (high confidence increase)
        - positive_prob >= 0.70 -> 1.2x (moderate boost)
        - positive_prob < 0.30 -> 0.5x (reduce size for negative sentiment)
        """
        prob = self._sentiment_cache.get(symbol)
        if prob is None:
            return 1.0
        if prob >= 0.85:
            return 1.5
        if prob >= 0.70:
            return 1.2
        if prob < 0.30:
            return 0.5
        return 1.0

    # ------------------------------------------------------------------
    # KIS signal data cache (investor flow / volume power)
    # ------------------------------------------------------------------

    async def _refresh_kis_signal_cache(self) -> None:
        """Fetch KIS investor and volume power data for active symbols."""
        now = datetime.now(KST)
        if (
            self._kis_signal_cache_ts
            and (now - self._kis_signal_cache_ts).total_seconds() < self._KIS_SIGNAL_CACHE_TTL
        ):
            return  # cache still fresh

        if not self._is_kis_available():
            return

        try:
            from shared.clients.kis.client import KISAPIClient
            from shared.clients.kis.endpoints.stock import StockEndpoints

            # Fetch for symbols that have positions or high recommendation scores
            target_symbols = set()
            for p in self.paper_trading.get_all_positions():
                target_symbols.add(p.symbol)
            for sym, score in self._recommendation_scores.items():
                if score >= 40.0:
                    target_symbols.add(sym)

            async with KISAPIClient() as client:
                stock_ep = StockEndpoints(client)
                for symbol in list(target_symbols)[:5]:  # limit API calls (was 10, reduced for rate limit)
                    try:
                        investor_resp = await stock_ep.get_investor(symbol)
                        investor_rows = investor_resp.get("output", []) if isinstance(investor_resp, dict) else []

                        vol_power = 100.0  # neutral default

                        # Extract foreign + institutional net buy from latest investor data
                        foreign_net = 0.0
                        institution_net = 0.0
                        if investor_rows and isinstance(investor_rows, list) and investor_rows:
                            latest = investor_rows[0] if isinstance(investor_rows[0], dict) else {}
                            foreign_net = float(latest.get("frgn_ntby_qty", 0) or 0)
                            institution_net = float(latest.get("orgn_ntby_qty", 0) or 0)

                        self._kis_signal_cache[symbol] = {
                            "vol_power": vol_power,
                            "foreign_net": foreign_net,
                            "institution_net": institution_net,
                        }
                        await asyncio.sleep(2.0)  # KIS rate limit (~1 req/sec shared across services)
                    except Exception as exc:
                        logger.debug("KIS signal fetch failed for %s: %s", symbol, exc)
                        await asyncio.sleep(3.0)  # back off more on failure

            self._kis_signal_cache_ts = now
            if self._kis_signal_cache:
                logger.info(
                    "Refreshed KIS signal cache: %d symbols", len(self._kis_signal_cache)
                )
        except ImportError:
            logger.debug("KIS signal endpoints not available -- skipping")
        except Exception as exc:
            logger.debug("KIS signal cache refresh failed: %s", exc)

    def _get_kis_signal_score(self, symbol: str) -> float:
        """Return a signal confidence score from KIS data (-1.0 to +1.0).

        Positive = bullish signals (foreign/institutional buying, high volume power).
        Negative = bearish signals (selling, low volume power).
        Returns 0.0 (neutral) if no data.
        """
        data = self._kis_signal_cache.get(symbol)
        if not data:
            return 0.0

        score = 0.0

        # Volume power contribution (체결강도)
        vol_power = data.get("vol_power", 100.0)
        if vol_power > 120:
            score += 0.3  # Strong buying pressure
        elif vol_power > 105:
            score += 0.1
        elif vol_power < 80:
            score -= 0.3  # Strong selling pressure
        elif vol_power < 95:
            score -= 0.1

        # Foreign investor contribution
        foreign_net = data.get("foreign_net", 0)
        if foreign_net > 0:
            score += min(0.35, foreign_net / 100000 * 0.1)  # cap at 0.35
        elif foreign_net < 0:
            score -= min(0.35, abs(foreign_net) / 100000 * 0.1)

        # Institutional investor contribution
        institution_net = data.get("institution_net", 0)
        if institution_net > 0:
            score += min(0.35, institution_net / 100000 * 0.1)
        elif institution_net < 0:
            score -= min(0.35, abs(institution_net) / 100000 * 0.1)

        return max(-1.0, min(1.0, score))

    # ------------------------------------------------------------------
    # Ensemble scoring (ML + TimeSeries + Anomaly + TA + 수급 + 감성)
    # ------------------------------------------------------------------

    async def _refresh_ensemble_scores(self) -> None:
        """종목별 앙상블 스코어를 갱신한다."""
        now = datetime.now(KST)
        if (
            self._ensemble_cache_ts
            and (now - self._ensemble_cache_ts).total_seconds() < self._ENSEMBLE_CACHE_TTL
        ):
            return

        for symbol in self.symbols:
            try:
                hist = self._price_history.get(symbol, [])
                if len(hist) < 30:
                    continue

                kis_data = self._kis_signal_cache.get(symbol, {})
                prob = self._sentiment_cache.get(symbol, 0.5)
                rec_score = self._recommendation_scores.get(symbol, 0.0)

                prices_arr = np.array(hist, dtype=np.float64)
                # 간단 RSI 계산
                delta = np.diff(prices_arr)
                gain = np.where(delta > 0, delta, 0.0)
                loss = np.where(delta < 0, -delta, 0.0)
                avg_gain = np.mean(gain[-14:]) if len(gain) >= 14 else 0.0
                avg_loss = np.mean(loss[-14:]) if len(loss) >= 14 else 1e-9
                rsi = 100 - (100 / (1 + avg_gain / max(avg_loss, 1e-9)))

                # MACD histogram
                if len(prices_arr) >= 26:
                    ema12 = prices_arr[-12:].mean()
                    ema26 = prices_arr[-26:].mean()
                    macd_hist = ema12 - ema26
                else:
                    macd_hist = 0.0

                # MA cross
                sma5 = float(np.mean(prices_arr[-5:])) if len(prices_arr) >= 5 else 0
                sma20 = float(np.mean(prices_arr[-20:])) if len(prices_arr) >= 20 else 0
                sma60 = float(np.mean(prices_arr[-60:])) if len(prices_arr) >= 60 else sma20

                score = self._ensemble_engine.score(
                    symbol=symbol,
                    technical_indicators={
                        "rsi": float(rsi),
                        "macd_histogram": float(macd_hist),
                        "ma_cross_5_20": 1 if sma5 > sma20 else 0,
                        "ma_cross_20_60": 1 if sma20 > sma60 else 0,
                    },
                    supply_demand_data={
                        "foreign_net": kis_data.get("foreign_net", 0.0),
                        "institution_net": kis_data.get("institution_net", 0.0),
                        "vol_power": kis_data.get("vol_power", 100.0),
                    },
                    sentiment_data={
                        "positive_prob": prob,
                        "hype_score": rec_score * 10,  # 0~10 → 0~100
                    },
                )
                self._ensemble_cache[symbol] = score
            except Exception as exc:
                logger.debug("Ensemble scoring failed for %s: %s", symbol, exc)

        self._ensemble_cache_ts = now
        if self._ensemble_cache:
            top = sorted(
                self._ensemble_cache.items(),
                key=lambda x: x[1].total_score,
                reverse=True,
            )[:5]
            logger.info(
                "Ensemble scores refreshed: %d symbols (top: %s)",
                len(self._ensemble_cache),
                [(s, f"{sc.total_score:.0f}/{sc.action.value}") for s, sc in top],
            )

    def _get_ensemble_score(self, symbol: str) -> Optional[EnsembleScore]:
        """종목의 최신 앙상블 스코어를 반환한다."""
        return self._ensemble_cache.get(symbol)

    # ------------------------------------------------------------------
    # Background trading loop
    # ------------------------------------------------------------------

    async def _run_loop(self) -> None:
        """
        Main trading loop.

        Each cycle:
          1. Check KIS availability; re-auth if needed
          2. Fetch price data for each symbol (skip if KIS unavailable in LIVE mode)
          3. Evaluate strategy signals (Golden/Death Cross)
          4. Execute trades if kill-switch permits
          5. Check exit conditions for open positions
          6. Periodic bookkeeping (balance snapshot)
          7. Sleep 30s until next cycle
        """
        logger.info("Trading loop started -- evaluating signals …")
        try:
            while not self._stop_event.is_set():
                self._cycle_count += 1

                # -- 0. Periodic KIS re-auth if auth failed ---
                if not self._kis_auth_ok and self._last_auth_attempt:
                    elapsed = (datetime.now(KST) - self._last_auth_attempt).total_seconds()
                    if elapsed >= self._KIS_REAUTH_INTERVAL:
                        logger.info("Attempting KIS API re-authentication...")
                        await self._try_kis_auth()

                # Reset cooldown if it has expired
                if self._kis_cooldown_until and datetime.now(KST) >= self._kis_cooldown_until:
                    self._kis_cooldown_until = None
                    self._kis_consecutive_failures = 0
                    logger.info("KIS API cooldown expired -- resuming API calls")

                # -- 0b. Check global trading lock ------------
                try:
                    self._global_lock_active = await self._trading_lock.is_locked()
                    import time as _time
                    self._last_lock_check_ts = _time.monotonic()
                except Exception:
                    self._global_lock_active = False

                if self._global_lock_active:
                    if self._cycle_count % 10 == 1:
                        status = await self._trading_lock.get_status()
                        reason = status.get("reason", "unknown") if status else "unknown"
                        logger.warning(
                            "Trading loop PAUSED -- global lock active (reason=%s, cycle=%d)",
                            reason, self._cycle_count,
                        )
                    # Periodic recovery probe: every ~60s (2 cycles), try a single
                    # lightweight API call to detect if KIS has recovered
                    if self._cycle_count % 2 == 0 and self._kis_auth_ok:
                        await self._probe_kis_recovery()
                    # Still sleep and check exits, but skip price fetch + strategy eval
                    self._check_exits()
                    try:
                        await asyncio.wait_for(self._stop_event.wait(), timeout=30.0)
                        break
                    except asyncio.TimeoutError:
                        pass
                    continue

                # -- 1. Price update --------------------------
                kis_available = self._is_kis_available()
                if not kis_available:
                    if self._cycle_count % 10 == 1:  # log every 10th cycle
                        logger.info(
                            "KIS API unavailable -- idle (cycle %d). "
                            "Will retry auth in %ds.",
                            self._cycle_count, self._KIS_REAUTH_INTERVAL,
                        )
                else:
                    # -- Hot symbols: positions + top recommendations (max ~60)
                    hot_symbols = self._get_hot_symbols()
                    for symbol in hot_symbols:
                        try:
                            price = await self._fetch_price(symbol)
                        except RuntimeError as exc:
                            logger.warning("Skipping %s this cycle: %s", symbol, exc)
                            continue
                        hist = self._price_history[symbol]
                        hist.append(price)
                        if len(hist) > self._MAX_HISTORY:
                            self._price_history[symbol] = hist[-self._MAX_HISTORY:]
                        # Rate-limit gap: shorter when KIS is being skipped (LS/Naver fallback)
                        import time as _time_mod
                        kis_skipped = (
                            _time_mod.monotonic() < self._price_provider._kis_rate_limited_until
                        )
                        await asyncio.sleep(0.5 if kis_skipped else 2.0)

                    # Update current prices on open positions + persist to DB
                    for pos in self.paper_trading.get_all_positions():
                        ph = self._price_history.get(pos.symbol)
                        if ph:
                            pos.update_price(Decimal(str(ph[-1])))
                    # Persist price-updated positions to DB every cycle
                    if self.paper_trading.repository:
                        for pos in self.paper_trading.get_all_positions():
                            self.paper_trading._queue_persistence(
                                self.paper_trading.repository.save_position(pos)
                            )

                # -- 2. Strategy evaluation -------------------
                # Refresh crawler sentiment data (non-blocking, cached)
                await self._refresh_sentiment_cache()
                # Refresh KIS investor/volume data (non-blocking, cached)
                await self._refresh_kis_signal_cache()
                # Refresh ensemble AI scores (non-blocking, cached)
                await self._refresh_ensemble_scores()
                # Refresh KIS available cash (cached, every 2 min)
                await self._refresh_kis_available_cash()

                if self.kill_switch.status == KillSwitchStatus.ACTIVE:
                    self._evaluate_all_symbols()

                # -- 3. Check exits for open positions --------
                # Skip if kill switch already triggered (all positions closed)
                if self.kill_switch.status == KillSwitchStatus.ACTIVE:
                    self._check_exits()

                # -- 4. Periodic bookkeeping ------------------
                if self._cycle_count % 10 == 0:
                    self.paper_trading.take_balance_snapshot()

                # -- 4a. Sync strategy stats to DB every cycle --
                await self._sync_strategy_stats()

                # -- 4b. Flush queued KIS orders (separate from DB persistence) --
                kis_pending = getattr(self, "_pending_kis_orders", [])
                if kis_pending:
                    self._pending_kis_orders = []
                    for coro in kis_pending:
                        try:
                            await coro
                        except Exception as exc:
                            logger.warning("KIS order execution failed: %s", exc)

                # -- 4c. Flush queued DB persistence ----------
                flushed = await self.paper_trading.flush_persistence()
                if flushed:
                    logger.debug("Flushed %d persistence tasks", flushed)

                # -- 5. Sleep until next cycle ----------------
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(), timeout=30.0,
                    )
                    break  # stop_event was set
                except asyncio.TimeoutError:
                    pass  # normal cycle timeout -- continue

        except asyncio.CancelledError:
            logger.debug("Trading loop cancelled")
        except Exception:
            logger.exception("Unexpected error in trading loop")
        finally:
            logger.info("Trading loop exited", cycles=self._cycle_count)

    # ------------------------------------------------------------------
    # Price data
    # ------------------------------------------------------------------

    _MAX_HOT_SYMBOLS = 60  # positions + top recommendations

    def _get_hot_symbols(self) -> List[str]:
        """Return prioritised symbols: positions + top recommendations.

        Instead of querying prices for all 4000+ symbols every cycle,
        focus on:
        1. Symbols with open positions (must monitor for exit signals)
        2. Top recommended symbols by score (up to _MAX_HOT_SYMBOLS total)
        """
        hot: dict[str, None] = {}  # ordered set

        # 1) All symbols with open positions
        for p in self.paper_trading.get_all_positions():
            hot[p.symbol] = None

        # 2) Top recommendations by score (descending)
        remaining = self._MAX_HOT_SYMBOLS - len(hot)
        if remaining > 0 and self._recommendation_scores:
            sorted_recs = sorted(
                self._recommendation_scores.items(),
                key=lambda x: x[1],
                reverse=True,
            )
            for sym, _score in sorted_recs:
                if sym not in hot:
                    hot[sym] = None
                    remaining -= 1
                    if remaining <= 0:
                        break

        result = list(hot.keys())
        # Ensure price_history exists for all hot symbols
        for s in result:
            if s not in self._price_history:
                self._price_history[s] = []
        if self._cycle_count <= 1 or self._cycle_count % 100 == 0:
            logger.info(
                "Hot symbols for cycle %d: %d (positions=%d, recs=%d/%d)",
                self._cycle_count,
                len(result),
                sum(1 for s in result if any(
                    p.symbol == s for p in self.paper_trading.get_all_positions()
                )),
                len(result) - sum(1 for s in result if any(
                    p.symbol == s for p in self.paper_trading.get_all_positions()
                )),
                len(self._recommendation_scores),
            )
        return result

    async def _fetch_price(self, symbol: str) -> float:
        """
        Fetch the latest close price for *symbol* via PriceProvider.

        Uses a three-tier fallback: KIS -> LS -> Naver.
        Falls back to the last known price when all providers fail,
        with a maximum staleness of 300 seconds.
        """
        result: Optional[PriceResult] = await self._price_provider.get_price(symbol)

        if result is not None:
            self._kis_consecutive_failures = 0
            logger.debug(
                "%s price for %s: %.0f",
                result.source.value, symbol, result.price,
            )
            return result.price

        # All providers failed -- track consecutive failures
        self._kis_consecutive_failures += 1
        if self._kis_consecutive_failures >= self._KIS_FAILURE_THRESHOLD:
            self._enter_kis_cooldown()

        # Use last known real price if available
        hist = self._price_history[symbol]
        if hist:
            logger.debug(
                "Using last known price for %s: %.0f (stale)",
                symbol, hist[-1],
            )
            return hist[-1]  # stale but real

        raise RuntimeError(
            f"No price available for {symbol} and no history"
        )

    # ------------------------------------------------------------------
    # Strategy evaluation
    # ------------------------------------------------------------------

    def _evaluate_all_symbols(self) -> None:
        """Run strategy on hot symbols, with recommendation-driven buying."""
        hot_symbols = self._get_hot_symbols()
        for symbol in hot_symbols:
            hist = self._price_history[symbol]
            kis_score = self._get_kis_signal_score(symbol)
            ensemble = self._get_ensemble_score(symbol)

            # Ensemble SELL override: if AI score is strongly bearish, skip buy
            if ensemble and ensemble.is_bearish:
                logger.info(
                    "Ensemble BEARISH for %s (score=%.0f, %s) -- skipping buy evaluation",
                    symbol, ensemble.total_score, ensemble.action.value,
                )
                # Still check if we should sell existing positions
                if hist and len(hist) >= 2:
                    positions = [
                        p for p in self.paper_trading.get_all_positions()
                        if p.symbol == symbol
                    ]
                    if positions:
                        class _EnsembleSellSignal:
                            close = hist[-1]
                            reason = (
                                f"Ensemble SELL: AI score={ensemble.total_score:.0f} "
                                f"({ensemble.action.value})"
                                f"{', flags=' + ','.join(ensemble.risk_flags[:2]) if ensemble.risk_flags else ''}"
                            )
                        self._handle_sell(symbol, _EnsembleSellSignal())
                continue

            if len(hist) < _WARMUP_BARS:
                # Not enough price data yet for MA evaluation.
                # For highly recommended stocks, buy at current price
                # if we have at least some price data.
                rec_score = self._recommendation_scores.get(symbol, 0)
                if rec_score >= 60.0 and len(hist) >= 2 and kis_score >= -0.3:
                    class _SimpleSignal:
                        signal = SignalType.BUY
                        close = hist[-1]
                        reason = (
                            f"Recommendation buy: total_score={rec_score:.1f} "
                            f"(warming up, {len(hist)}/{_WARMUP_BARS} bars)"
                            f"{f', KIS신호={kis_score:+.2f}' if kis_score != 0 else ''}"
                        )
                    self._handle_buy(symbol, _SimpleSignal())
                continue

            prices_arr = np.array(hist, dtype=np.float64)
            try:
                signal = self.strategy.evaluate(prices_arr)
            except ValueError:
                continue

            if signal.signal == SignalType.BUY:
                # KIS bearish signal can block a BUY
                if kis_score < -0.5:
                    logger.info(
                        "BUY blocked for %s: KIS signal bearish (%.2f)", symbol, kis_score
                    )
                    continue
                # Ensemble bearish can also block a BUY
                if ensemble and ensemble.total_score < 40:
                    logger.info(
                        "BUY blocked for %s: ensemble score low (%.0f)", symbol, ensemble.total_score
                    )
                    continue
                self._handle_buy(symbol, signal)
            elif signal.signal == SignalType.SELL:
                self._handle_sell(symbol, signal)
            elif signal.signal == SignalType.HOLD:
                # For recommended stocks with HOLD (no crossover),
                # still buy if recommendation score is high enough
                # and MA trend is not bearish (short > long)
                rec_score = self._recommendation_scores.get(symbol, 0)
                if rec_score >= 6.0 and signal.short_ma > signal.long_ma and kis_score >= -0.3:
                    # Also check ensemble score for HOLD->BUY decisions
                    if ensemble and ensemble.total_score < 45:
                        continue
                    class _RecSignal:
                        close = signal.close
                        reason = (
                            f"Recommendation buy: total_score={rec_score:.1f}, "
                            f"MA trend bullish (short={signal.short_ma:.0f} > long={signal.long_ma:.0f})"
                            f"{f', KIS신호={kis_score:+.2f}' if kis_score != 0 else ''}"
                        )
                    self._handle_buy(symbol, _RecSignal())

    def _handle_buy(self, symbol: str, signal) -> None:
        """Enter a long position if we don't already hold one."""
        # Skip if already in this symbol
        existing = [
            p for p in self.paper_trading.get_all_positions()
            if p.symbol == symbol
        ]
        if existing:
            return

        # Gate: skip BUY if KIS available cash is too low
        price = float(signal.close)

        # Fixed 2 % of current balance per trade, adjusted by sentiment + KIS signal + ensemble
        balance = self.paper_trading.get_balance()
        available = float(balance.get("current_balance", 0))
        sentiment_mult = self._get_sentiment_multiplier(symbol)
        kis_score = self._get_kis_signal_score(symbol)
        # KIS signal adjusts position size: strong bullish +20%, strong bearish -30%
        kis_mult = 1.0 + (kis_score * 0.3)
        kis_mult = max(0.7, min(1.3, kis_mult))
        # Ensemble score adjusts position size: high score +30%, low score -20%
        ensemble = self._get_ensemble_score(symbol)
        ensemble_mult = 1.0
        if ensemble:
            if ensemble.total_score >= 75:
                ensemble_mult = 1.3
            elif ensemble.total_score >= 65:
                ensemble_mult = 1.15
            elif ensemble.total_score < 40:
                ensemble_mult = 0.8
        alloc = available * 0.02 * sentiment_mult * kis_mult * ensemble_mult
        price = float(signal.close)
        quantity = max(1, int(alloc / price))

        # Check KIS available cash AFTER quantity calculation
        if self._kis_available_cash is not None:
            order_cost = price * quantity
            if self._kis_available_cash < order_cost:
                logger.info(
                    "BUY skipped for %s: KIS cash insufficient (available=%s, need=%s, qty=%d)",
                    symbol, f"{self._kis_available_cash:,.0f}", f"{order_cost:,.0f}", quantity,
                )
                return

        if abs(sentiment_mult - 1.0) > 0.01 or abs(kis_mult - 1.0) > 0.01:
            logger.info(
                "Signal adjustment for %s: sentiment_mult=%.1f (prob=%.2f), kis_mult=%.2f (score=%.2f)",
                symbol, sentiment_mult,
                self._sentiment_cache.get(symbol, 0.5),
                kis_mult, kis_score,
            )

        self.place_order(
            symbol=symbol,
            side="BUY",
            quantity=quantity,
            price=Decimal(str(price)),
            reason=signal.reason,
        )

    def _handle_sell(self, symbol: str, signal) -> None:
        """Close an existing position on a SELL/Death-Cross signal."""
        positions = [
            p for p in self.paper_trading.get_all_positions()
            if p.symbol == symbol
        ]
        if not positions:
            return

        for pos in positions:
            pre_realized = pos.realized_pnl
            self.place_order(
                symbol=symbol,
                side="SELL",
                quantity=pos.quantity,
                price=Decimal(str(float(signal.close))),
                reason=signal.reason,
            )
            # Report actual realized PnL (not stale unrealized)
            actual_pnl = float(pos.realized_pnl - pre_realized)
            self.kill_switch.update_realized_pnl(actual_pnl)

    def _check_exits(self) -> None:
        """Check stop-loss / take-profit for open positions."""
        for pos in self.paper_trading.get_all_positions():
            symbol = pos.symbol
            hist = self._price_history.get(symbol, [])
            if not hist:
                continue

            current_price = hist[-1]
            entry_price = float(pos.avg_entry_price)

            # Hard stop-loss at −5 %
            if current_price <= entry_price * 0.95:
                pre_realized = pos.realized_pnl
                self.place_order(
                    symbol=symbol,
                    side="SELL",
                    quantity=pos.quantity,
                    price=Decimal(str(current_price)),
                    reason=f"Hard stop-loss triggered ({current_price:.0f} <= {entry_price * 0.95:.0f})",
                )
                actual_pnl = float(pos.realized_pnl - pre_realized)
                self.kill_switch.update_realized_pnl(actual_pnl)

            # Take-profit at +10 %
            elif current_price >= entry_price * 1.10:
                pre_realized = pos.realized_pnl
                self.place_order(
                    symbol=symbol,
                    side="SELL",
                    quantity=pos.quantity,
                    price=Decimal(str(current_price)),
                    reason=f"Take-profit triggered ({current_price:.0f} >= {entry_price * 1.10:.0f})",
                )
                actual_pnl = float(pos.realized_pnl - pre_realized)
                self.kill_switch.update_realized_pnl(actual_pnl)

    # ------------------------------------------------------------------
    # Kill switch callbacks
    # ------------------------------------------------------------------

    def _close_all_positions(self) -> int:
        """Close all open positions -- called by kill switch on trigger."""
        positions = self.paper_trading.get_all_positions()
        closed = 0
        for pos in positions:
            hist = self._price_history.get(pos.symbol, [])
            price = Decimal(str(hist[-1])) if hist else pos.current_price
            self.place_order(
                symbol=pos.symbol,
                side="SELL",
                quantity=pos.quantity,
                price=price,
                reason="Kill switch triggered -- emergency close",
            )
            closed += 1
        return closed

    def _cancel_all_orders(self) -> int:
        """Cancel all pending orders -- called by kill switch on trigger."""
        pending = self.paper_trading.get_all_orders(status="PENDING")
        cancelled = 0
        for order in pending:
            if self.paper_trading.cancel_order(order.order_id):
                cancelled += 1
        return cancelled

    # ------------------------------------------------------------------
    # Strategy stats sync (updates DB strategy table with paper trade stats)
    # ------------------------------------------------------------------

    async def _sync_strategy_stats(self) -> None:
        """Sync paper trade stats to the strategies DB table."""
        try:
            from shared.database.session import get_session_factory
            from sqlalchemy import text

            # Use in-memory journal count OR query DB for total
            local_trades = len(self.journal.entries)

            session_factory = get_session_factory()
            async with session_factory() as session:
                # Get total trades from DB (includes previous sessions)
                result = await session.execute(
                    text("SELECT count(*) FROM trading_journal WHERE status='EXECUTED'")
                )
                db_trades = result.scalar() or 0

                total_trades = max(local_trades, db_trades)
                if total_trades == 0:
                    return

                # Count winning/losing from closed positions (local session)
                closed = [p for p in self.paper_trading.positions.values() if p.closed_at]
                winning = sum(1 for p in closed if p.realized_pnl > 0)
                losing = sum(1 for p in closed if p.realized_pnl < 0)
                win_rate = (winning / len(closed) * 100) if closed else 0.0

                # Total PnL (realized + unrealized) from current session
                balance = self.paper_trading.get_balance()
                initial = float(balance.get("initial_balance", 10_000_000))
                equity = float(balance.get("total_equity", initial))
                total_pnl = equity - initial
                total_return_pct = (total_pnl / initial * 100) if initial > 0 else 0.0

                await session.execute(
                    text("""
                        UPDATE strategies
                        SET total_trades = :trades,
                            winning_trades = :wins,
                            losing_trades = :losses,
                            win_rate = :wr,
                            total_pnl = :pnl,
                            total_return_pct = :ret,
                            last_run_at = NOW(),
                            updated_at = NOW()
                        WHERE status = 'ACTIVE'
                    """),
                    {
                        "trades": total_trades,
                        "wins": winning,
                        "losses": losing,
                        "wr": round(win_rate, 2),
                        "pnl": round(total_pnl, 2),
                        "ret": round(total_return_pct, 4),
                    },
                )
                await session.commit()
            logger.info("Synced strategy stats: trades=%d, pnl=%.0f", total_trades, total_pnl)
        except Exception as exc:
            logger.warning("Strategy stats sync failed: %s", exc)

    # ------------------------------------------------------------------
    # Order execution (single entry-point keeps PaperTrading + Journal in sync)
    # ------------------------------------------------------------------

    async def _execute_kis_order(
        self, symbol: str, side: str, quantity: int, price: Decimal
    ) -> Optional[Dict[str, Any]]:
        """Submit a real order to KIS API (LIVE mode only).

        Returns the KIS API response dict on success, or *None* on failure
        (in which case the caller should fall-back to paper execution so that
        journal / paper-tracking remain consistent).

        After submitting the order, polls ``inquire_daily_ccld`` for up to
        10 seconds to confirm whether the order was filled.
        """
        try:
            from shared.clients.kis.client import KISAPIClient
            from shared.clients.kis.endpoints.stock import StockEndpoints

            async with KISAPIClient() as client:
                stock_ep = StockEndpoints(client)
                response = await stock_ep.place_order(
                    stock_code=symbol,
                    order_side=side,
                    quantity=quantity,
                    price=None,        # market order -> price=None, order_type="01"
                    order_type="01",   # 시장가
                )
            logger.info(
                "KIS real order submitted",
                symbol=symbol,
                side=side,
                qty=quantity,
                response=response,
            )

            # --- A2.3: Order fill confirmation polling ---
            if response:
                fill_confirmed = await self._poll_order_fill(symbol, side, quantity)
                if fill_confirmed:
                    logger.info("KIS order fill CONFIRMED for %s", symbol)
                else:
                    logger.warning(
                        "KIS order fill NOT confirmed within timeout for %s -- "
                        "paper order remains SUBMITTED for reconciliation",
                        symbol,
                    )

            return response
        except Exception as exc:
            logger.error(
                "KIS real order FAILED -- falling back to paper execution",
                symbol=symbol,
                side=side,
                qty=quantity,
                error=str(exc),
            )
            return None

    async def _poll_order_fill(
        self, symbol: str, side: str, quantity: int, *, max_wait: float = 10.0, interval: float = 1.0
    ) -> bool:
        """
        Poll KIS ``inquire_daily_ccld`` to confirm order fill.

        Args:
            symbol: Stock code.
            side: ``"BUY"`` or ``"SELL"``.
            quantity: Expected fill quantity.
            max_wait: Max seconds to poll (default 10).
            interval: Poll interval in seconds (default 1).

        Returns:
            ``True`` if a matching fill is found, ``False`` otherwise.
        """
        import time

        def _inquire_sync():
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            env_dv = "demo" if (not ka.getTREnv().my_token or ka.isPaperTrading()) else "real"
            return dsf.inquire_daily_ccld(
                env_dv=env_dv,
                inqr_dvsn="00",       # 역순
                sll_buy_dvsn_cd="00",  # 매도매수 전체
                inqr_strt_dt=datetime.now(KST).strftime("%Y%m%d"),
                inqr_end_dt=datetime.now(KST).strftime("%Y%m%d"),
            )

        start = time.monotonic()
        while (time.monotonic() - start) < max_wait:
            try:
                result = await asyncio.wait_for(
                    asyncio.to_thread(_inquire_sync),
                    timeout=5.0,
                )
                # result is typically (DataFrame, DataFrame) or single DataFrame
                df = result[0] if isinstance(result, tuple) else result
                if df is not None and not df.empty:
                    # Look for matching fill
                    for _, row in df.iterrows():
                        row_symbol = str(row.get("pdno", "")).strip()
                        row_side = "BUY" if str(row.get("sll_buy_dvsn_cd", "")) == "02" else "SELL"
                        row_qty = int(row.get("tot_ccld_qty", 0))
                        if row_symbol == symbol and row_side == side and row_qty >= quantity:
                            return True
            except Exception as exc:
                logger.debug("Fill poll error: %s", exc)

            await asyncio.sleep(interval)

        return False

    def _build_portfolio_state(self) -> Dict[str, Any]:
        """Build a portfolio_state dict for the shared RiskManager."""
        balance = self.paper_trading.get_balance()
        positions: Dict[str, Dict[str, Any]] = {}
        for pos in self.paper_trading.get_all_positions():
            positions[pos.symbol] = {
                "quantity": pos.quantity,
                "market_value": float(pos.quantity) * float(pos.current_price),
            }
        return {
            "equity": balance.get("total_equity", float(self.initial_capital)),
            "positions": positions,
            "timestamp": datetime.now(KST),
        }

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: Decimal,
        reason: str,
        *,
        avg_daily_volume: int = 0,
        urgency: str = "NORMAL",
    ) -> Dict[str, Any]:
        """
        Place an order through the paper trading engine and log to journal.

        This is the single entry-point for all trade execution, ensuring
        both PaperTradingEngine and TradingJournal stay in sync.

        If KIS API auth is available, submits a real market order to KIS API
        via ``StockEndpoints.place_order()`` **in addition to** recording the
        trade in PaperTradingEngine for local P/L tracking and journal logging.

        When *avg_daily_volume* is supplied (>0), the SmartOrderRouter selects
        an optimal execution algorithm (TWAP / VWAP / Iceberg) and records the
        recommendation in the journal.  Actual execution still sends a single
        market order to KIS for now; full slice execution is a future extension.
        """
        # --- SmartOrderRouter recommendation ---
        algo_recommendation: Optional[str] = None
        if avg_daily_volume > 0:
            try:
                algo = self._order_router.select_algorithm(
                    order_quantity=quantity,
                    avg_daily_volume=avg_daily_volume,
                    urgency=urgency,
                )
                slices = algo.generate_orders(
                    symbol=symbol,
                    side=side,
                    current_price=price,
                    start_time=datetime.now(KST),
                )
                algo_recommendation = type(algo).__name__
                logger.info(
                    "SmartOrderRouter recommendation",
                    algo=algo_recommendation,
                    total_slices=len(slices),
                    quantity=quantity,
                    adv=avg_daily_volume,
                    urgency=urgency,
                )
            except Exception as exc:
                logger.warning("SmartOrderRouter failed -- proceeding with market order: %s", exc)
        # --- Global Trading Lock gate ---
        # Cached flag is updated every cycle. For extra safety, also check
        # the last-refresh timestamp -- if stale, assume locked.
        lock_active = getattr(self, "_global_lock_active", False)
        if not lock_active:
            # If the lock state hasn't been refreshed for >120s, treat as stale -> locked
            # (increased from 60s because price fetching for many symbols can exceed 60s)
            import time as _time
            last_lock_check = getattr(self, "_last_lock_check_ts", 0.0)
            if _time.monotonic() - last_lock_check > 120.0:
                lock_active = True  # conservative: assume locked when stale
        if lock_active:
            logger.warning(
                "Order REJECTED -- global trading lock active",
                symbol=symbol,
                side=side,
                qty=quantity,
            )
            return {
                "order_id": None,
                "status": "REJECTED",
                "reason": "GLOBAL_TRADING_LOCK",
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
            }

        # --- Shared RiskManager pre-trade gating ---
        try:
            portfolio_state = self._build_portfolio_state()
            allowed, violations = self._shared_risk.can_open_position(
                portfolio_state, symbol, quantity, price, side,
            )
            if not allowed:
                violation_reasons = [str(v) for v in violations]
                logger.warning(
                    "Order REJECTED by SharedRiskManager",
                    symbol=symbol,
                    side=side,
                    qty=quantity,
                    violations=violation_reasons,
                )
                return {
                    "order_id": None,
                    "status": "REJECTED",
                    "reason": f"RISK_VIOLATION: {'; '.join(violation_reasons)}",
                    "symbol": symbol,
                    "side": side,
                    "quantity": quantity,
                }
        except Exception as exc:
            # Risk check failure should not block trading -- log and continue
            logger.warning("SharedRiskManager check failed -- proceeding: %s", exc)

        # --- KIS API order (queued for async execution in a separate list) ---
        if getattr(self, "_kis_auth_ok", False):
            coro = self._execute_kis_order(symbol, side, quantity, price)
            # Queue KIS orders separately from DB persistence to avoid interleaving
            if not hasattr(self, "_pending_kis_orders"):
                self._pending_kis_orders: list = []
            self._pending_kis_orders.append(coro)

        # --- Paper execution (always, for local tracking) ---
        order = self.paper_trading.place_order(
            symbol=symbol,
            side=side,
            order_type="MARKET",
            quantity=quantity,
            price=price,
        )

        # Map order status -> journal TradeStatus
        # OrderStatus has FILLED/PARTIALLY_FILLED/REJECTED/EXPIRED/SUBMITTED
        # but TradeStatus only has PENDING/EXECUTED/FAILED/CANCELLED
        _ORDER_TO_JOURNAL: Dict[str, str] = {
            "FILLED": "EXECUTED",
            "PARTIALLY_FILLED": "EXECUTED",
            "SUBMITTED": "PENDING",
            "REJECTED": "FAILED",
            "EXPIRED": "CANCELLED",
        }
        journal_status = _ORDER_TO_JOURNAL.get(
            order.status.value, order.status.value
        )

        # Log to journal
        self.journal.log_trade(
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            strategy=self.strategy_name,
            trigger_reason={
                "condition": reason,
                "indicator_values": {},
                "algo_recommendation": algo_recommendation,
            },
            status=journal_status,
            executed_price=order.avg_fill_price if order.avg_fill_price else None,
            commission=order.commission,
            tax=order.tax,
        )

        logger.info(
            "Order placed via TradingEngine",
            symbol=symbol,
            side=side,
            qty=quantity,
            price=str(price),
            order_id=order.order_id,
            status=order.status.value,
            algo=algo_recommendation,
        )

        result = order.to_dict()
        if algo_recommendation:
            result["algo_recommendation"] = algo_recommendation
        return result

    # ------------------------------------------------------------------
    # Query methods (consumed by API endpoints)
    # ------------------------------------------------------------------

    def get_positions(self) -> List[Dict[str, Any]]:
        """Return open positions as plain dicts."""
        return [p.to_dict() for p in self.paper_trading.get_all_positions()]

    def get_journal_entries(
        self, limit: int = 100, offset: int = 0
    ) -> Dict[str, Any]:
        """Return journal entries as paginated dict."""
        entries = self.journal.get_entries(limit=limit + offset)
        paged = entries[offset: offset + limit]
        return {
            "entries": [e.to_dict() for e in paged],
            "total": len(self.journal.entries),
            "limit": limit,
            "offset": offset,
        }

    def get_balance(self) -> Dict[str, Any]:
        """Return current paper trading balance."""
        return self.paper_trading.get_balance()

    def get_status(self) -> Dict[str, Any]:
        """Aggregate engine status for the /control/status endpoint."""
        positions = self.paper_trading.get_all_positions()
        balance = self.paper_trading.get_balance()
        return {
            "running": self._running,
            "strategy": self.strategy_name,
            "symbols": self.symbols,
            "mode": "live" if self._kis_auth_ok else "local",
            "started_at": self._started_at.isoformat() if self._started_at else None,
            "cycles": self._cycle_count,
            "active_positions": len(positions),
            "pending_orders": len(
                self.paper_trading.get_all_orders(status="PENDING")
            ),
            "balance": float(balance.get("current_balance", 0)),
            "equity": float(balance.get("total_equity", 0)),
        }

    # ------------------------------------------------------------------
    # KIS Account / Order Inquiry (live broker data)
    # ------------------------------------------------------------------

    async def _refresh_kis_available_cash(self) -> Optional[float]:
        """Fetch available cash (주문가능현금) from KIS account summary.

        Caches the result and only re-fetches if the cache has expired
        (default: every 2 minutes).  Returns the cached value on failure.
        """
        import time as _time
        now = _time.monotonic()
        if (now - self._kis_cash_last_checked) < self._KIS_CASH_CHECK_INTERVAL:
            return self._kis_available_cash

        if not self._is_kis_available():
            return self._kis_available_cash

        try:
            from shared.clients.kis.client import KISAPIClient
            from shared.core.config import settings

            async with KISAPIClient() as client:
                response = await client.get(
                    "/uapi/domestic-stock/v1/trading/inquire-balance",
                    headers={"tr_id": "VTTC8434R", "custtype": "P"},
                    params={
                        "CANO": settings.kis_cano,
                        "ACNT_PRDT_CD": settings.kis_account_product_code,
                        "AFHR_FLPR_YN": "N", "OFL_YN": "",
                        "INQR_DVSN": "02", "UNPR_DVSN": "01",
                        "FUND_STTL_ICLD_YN": "N",
                        "FNCG_AMT_AUTO_RDPT_YN": "N",
                        "PRCS_DVSN": "01",
                        "CTX_AREA_FK100": "", "CTX_AREA_NK100": "",
                    },
                )
            # output2 contains account summary
            output2 = response.get("output2", [])
            if output2:
                rec = output2[0]
                # dnca_tot_amt = 예수금총액 (T+2 결제 때문에 마이너스일 수 있음)
                # nxdy_excc_amt = D+2 정산금액 (실제 주문가능 현금)
                # nass_amt = 순자산금액
                nxdy = float(rec.get("nxdy_excc_amt", 0))
                deposit = float(rec.get("dnca_tot_amt", 0))
                nass = float(rec.get("nass_amt", 0))
                pchs = float(rec.get("pchs_amt_smtl_amt", 0))
                evlu = float(rec.get("evlu_amt_smtl_amt", 0))
                # Use D+2 settlement amount (nxdy_excc_amt) as orderable cash.
                # If D+2 is negative, the account is over-leveraged — block new buys.
                # Only fall back to deposit when nxdy is exactly 0 (not returned by API).
                if nxdy < 0:
                    cash = 0.0
                    logger.warning(
                        "KIS D+2 settlement negative (%.0f) — no cash available for new orders",
                        nxdy,
                    )
                elif nxdy > 0:
                    cash = nxdy
                else:
                    cash = max(deposit, 0)
                self._kis_available_cash = cash
                self._kis_cash_last_checked = now
                logger.info(
                    "KIS available cash: %.0f (nxdy=%.0f, dnca=%.0f, nass=%.0f, pchs=%.0f)",
                    cash, nxdy, deposit, nass, pchs,
                )
                return cash
        except Exception as exc:
            logger.warning("KIS cash balance check failed: %s", exc)
        return self._kis_available_cash

    async def get_kis_orderable_qty(self, symbol: str, price: int) -> Optional[Dict[str, Any]]:
        """Query KIS for orderable quantity (매수가능수량, inquire_psbl_order)."""
        if not self._is_kis_available():
            return None
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(
                dsf.inquire_psbl_order, pdno=symbol, ord_unpr=str(price),
            )
            ka.smart_sleep()
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records")[0] if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS inquire_psbl_order failed for %s: %s", symbol, exc)
            return None

    async def get_kis_sellable_qty(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Query KIS for sellable quantity (매도가능수량, inquire_psbl_sell)."""
        if not self._is_kis_available():
            return None
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(dsf.inquire_psbl_sell, pdno=symbol)
            ka.smart_sleep()
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records")[0] if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS inquire_psbl_sell failed for %s: %s", symbol, exc)
            return None

    async def get_kis_balance(self) -> Optional[Dict[str, Any]]:
        """Query KIS for real account balance (inquire_balance)."""
        if not self._is_kis_available():
            return None
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            env = ka.getTREnv()
            env_dv = "demo" if ka.isPaperTrading() else "real"
            result = await asyncio.to_thread(
                dsf.inquire_balance,
                env_dv=env_dv,
                cano=env.my_acct,
                acnt_prdt_cd=env.my_prod,
                afhr_flpr_yn="N",
                inqr_dvsn="02",
                unpr_dvsn="01",
                fund_sttl_icld_yn="N",
                fncg_amt_auto_rdpt_yn="N",
                prcs_dvsn="00",
            )
            ka.smart_sleep()
            if result is not None and isinstance(result, tuple) and len(result) == 2:
                positions_df, summary_df = result
                return {
                    "positions": positions_df.to_dict(orient="records") if positions_df is not None and not positions_df.empty else [],
                    "summary": summary_df.to_dict(orient="records") if summary_df is not None and not summary_df.empty else [],
                }
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records") if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS inquire_balance failed: %s", exc)
            return None

    async def get_kis_cancellable_orders(self) -> Optional[Dict[str, Any]]:
        """Query KIS for cancellable/revisable orders (inquire_psbl_rvsecncl)."""
        if not self._is_kis_available():
            return None
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            result = await asyncio.to_thread(dsf.inquire_psbl_rvsecncl)
            ka.smart_sleep()
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records") if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS inquire_psbl_rvsecncl failed: %s", exc)
            return None
