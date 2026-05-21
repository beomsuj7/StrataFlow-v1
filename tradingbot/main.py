#!/usr/bin/env python3
"""
Trading Bot Entry Point - Refactored with Graceful Shutdown
============================================================

Bot 서비스의 진입점 (IMPORTANT_PROJECT_GOAL.md 구조 준수)

Features:
- SIGTERM/SIGINT graceful shutdown
- Pending order completion
- Position cleanup before exit
- Configurable shutdown timeout

Usage:
    python tradingbot/main.py
    python tradingbot/main.py --strategy MovingAverage --symbols 005930,000660
"""
import asyncio
import sys
import argparse
import signal
from typing import List, Optional
from datetime import datetime, timezone

from shared.core.config import settings
from shared.core.logger import get_logger, setup_logging
from tradingbot.app.engine import TradingEngine
from shared.core.timezone import KST

# Setup logging with automatic error file logging
setup_logging(
    log_level=settings.log_level,
    log_format=settings.log_format,
    log_file=settings.log_file,
    environment=settings.environment,
    service_name="tradingbot",
    error_log_dir="/app/logs",
)

logger = get_logger(__name__)

# Global flags for graceful shutdown
shutdown_event = asyncio.Event()
shutdown_timeout = 30.0  # Maximum seconds to wait for pending operations

# Global bot engine (initialized on /control/start)
_engine: Optional[TradingEngine] = None

# Global bot status for health check
bot_status = {
    "status": "idle",
    "start_time": datetime.now(KST).isoformat(),
    "strategy": None,
    "symbols": [],
    "mode": None,
    "pending_orders": 0,
    "active_positions": 0
}


# =====================================
# Health Check Server (for Docker)
# =====================================

async def start_health_server():
    """
    Start a simple HTTP server for Docker health checks
    Runs on port 8001 by default (internal container port)
    """
    import json
    from decimal import Decimal
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel
    import uvicorn

    class _DecimalEncoder(json.JSONEncoder):
        def default(self, obj):
            if isinstance(obj, Decimal):
                return float(obj)
            return super().default(obj)

    def _safe_json_response(content, **kwargs):
        """JSONResponse that handles Decimal serialization."""
        body = json.dumps(content, cls=_DecimalEncoder, ensure_ascii=False)
        return JSONResponse(content=json.loads(body), **kwargs)
    
    health_app = FastAPI(title="Trading Bot API")
    
    # =====================================
    # Schemas
    # =====================================
    
    class StartBotRequest(BaseModel):
        """Start bot request"""
        strategy: str = "MovingAverage"
        symbols: list[str] = ["005930"]
    
    class BotControlResponse(BaseModel):
        """Bot control response"""
        success: bool
        message: str
        status: str
    
    # =====================================
    # Health & Root Endpoints
    # =====================================
    
    @health_app.get("/health")
    async def health():
        """Comprehensive health check endpoint for Docker and monitoring."""
        # Base info
        health_data = {
            "status": bot_status["status"],
            "service": "trading-bot",
            "start_time": bot_status["start_time"],
            "strategy": bot_status["strategy"],
            "symbols": bot_status["symbols"],
            "mode": bot_status["mode"],
            "pending_orders": bot_status["pending_orders"],
            "active_positions": bot_status["active_positions"],
            "timestamp": datetime.now(KST).isoformat(),
        }

        # A5.1 -- Extended diagnostics
        deps = {}

        # PostgreSQL ping
        try:
            from shared.database.session import get_session
            async with get_session() as session:
                from sqlalchemy import text
                await session.execute(text("SELECT 1"))
            deps["database"] = "healthy"
        except Exception as exc:
            deps["database"] = f"unhealthy: {exc}"

        # Redis ping
        try:
            from shared.core.redis_client import get_redis
            redis = await get_redis()
            await redis.ping()
            deps["redis"] = "healthy"
        except Exception as exc:
            deps["redis"] = f"unhealthy: {exc}"

        # KIS auth status
        if _engine:
            deps["kis_auth"] = "ok" if getattr(_engine, "_kis_auth_ok", False) else "unavailable"
        else:
            deps["kis_auth"] = "engine_not_started"

        # Circuit breaker stats
        try:
            from shared.core.resilience.circuit_breaker import get_all_circuit_breaker_stats
            deps["circuit_breakers"] = get_all_circuit_breaker_stats()
        except Exception:
            deps["circuit_breakers"] = []

        # Kill switch status
        if _engine:
            deps["kill_switch"] = _engine.kill_switch.status.value
        else:
            deps["kill_switch"] = "unknown"

        # Trading lock
        try:
            from shared.core.resilience.trading_lock import TradingLock
            lock = TradingLock()
            deps["trading_lock"] = "LOCKED" if await lock.is_locked() else "UNLOCKED"
        except Exception:
            deps["trading_lock"] = "unknown"

        health_data["dependencies"] = deps
        return JSONResponse(content=health_data)
    
    @health_app.get("/")
    async def root():
        """Root endpoint"""
        return JSONResponse(content={
            "service": "trading-bot",
            "status": bot_status["status"],
            "version": "1.0.0",
            "timestamp": datetime.now(KST).isoformat()
        })
    
    # =====================================
    # Control Endpoints
    # =====================================
    
    @health_app.post("/control/start")
    async def start_bot(request: StartBotRequest):
        """Start the trading bot"""
        global _engine
        
        if bot_status["status"] == "running":
            raise HTTPException(
                status_code=409,
                detail="Bot is already running"
            )
        
        # Create and start a real TradingEngine
        from decimal import Decimal
        _engine = TradingEngine(
            strategy_name=request.strategy,
            symbols=request.symbols,
            initial_capital=Decimal("10000000"),
        )
        await _engine.start()
        
        # Sync global status from real engine
        engine_status = _engine.get_status()
        bot_status["status"] = "running"
        bot_status["strategy"] = request.strategy
        bot_status["symbols"] = request.symbols
        bot_status["mode"] = engine_status["mode"]
        bot_status["active_positions"] = engine_status["active_positions"]
        bot_status["pending_orders"] = engine_status["pending_orders"]
        
        logger.info(
            "Bot started via API (real TradingEngine)",
            strategy=request.strategy,
            symbols=request.symbols,
            mode=bot_status["mode"]
        )
        
        return BotControlResponse(
            success=True,
            message=f"Bot started with {request.strategy} strategy",
            status="running"
        )
    
    @health_app.post("/control/stop")
    async def stop_bot():
        """Stop the trading bot"""
        global _engine
        
        if bot_status["status"] == "stopped":
            return BotControlResponse(
                success=True,
                message="Bot is already stopped",
                status="stopped"
            )
        
        # Stop real engine
        if _engine is not None:
            await _engine.stop()
            
            # Log final stats before teardown
            positions = _engine.paper_trading.get_all_positions()
            if positions:
                logger.warning(
                    "Stopping bot with active positions",
                    positions=len(positions)
                )
            
            _engine = None
        
        bot_status["status"] = "stopped"
        bot_status["active_positions"] = 0
        bot_status["pending_orders"] = 0
        
        # Mark strategy as STOPPED in DB so auto-recovery doesn't restart it
        try:
            from shared.database.session import get_session_factory
            from sqlalchemy import text as _sa_text
            _sf = get_session_factory()
            async with _sf() as _sess:
                await _sess.execute(_sa_text(
                    "UPDATE strategies SET status = 'STOPPED', updated_at = NOW() "
                    "WHERE status = 'ACTIVE'"
                ))
                await _sess.commit()
        except Exception as _exc:
            logger.warning("Failed to mark strategy as STOPPED: %s", _exc)
        
        logger.info("Bot stopped via API")
        
        return BotControlResponse(
            success=True,
            message="Bot stopped successfully",
            status="stopped"
        )
    
    @health_app.get("/control/status")
    async def get_status():
        """Get detailed bot status"""
        # Merge real engine status if available
        extra = {}
        if _engine is not None:
            extra = _engine.get_status()
        
        return JSONResponse(content={
            "status": bot_status["status"],
            "strategy": extra.get("strategy", bot_status["strategy"]),
            "symbols": extra.get("symbols", bot_status["symbols"]),
            "mode": extra.get("mode", bot_status["mode"]),
            "pending_orders": extra.get("pending_orders", bot_status["pending_orders"]),
            "active_positions": extra.get("active_positions", bot_status["active_positions"]),
            "start_time": bot_status["start_time"],
            "uptime_seconds": (
                datetime.now(KST) - 
                datetime.fromisoformat(bot_status["start_time"])
            ).total_seconds(),
            "cycles": extra.get("cycles", 0),
            "balance": extra.get("balance", 0),
            "equity": extra.get("equity", 0),
            "timestamp": datetime.now(KST).isoformat()
        })
    
    @health_app.get("/journal")
    async def get_journal(
        limit: int = 100,
        offset: int = 0
    ):
        """Get trading journal entries from real TradingEngine"""
        if _engine is None:
            return JSONResponse(content={
                "entries": [],
                "total": 0,
                "limit": limit,
                "offset": offset
            })
        
        return _safe_json_response(_engine.get_journal_entries(
            limit=limit, offset=offset
        ))
    
    @health_app.get("/positions")
    async def get_positions():
        """Get current bot positions from real PaperTradingEngine"""
        if _engine is None:
            return JSONResponse(content={
                "positions": [],
                "total_positions": 0,
                "total_value": 0,
                "total_pnl": 0
            })
        
        positions = _engine.get_positions()
        total_value = sum(
            float(p.get("market_value", 0)) for p in positions
        )
        total_pnl = sum(
            float(p.get("unrealized_pnl", 0)) for p in positions
        )
        
        return _safe_json_response({
            "positions": positions,
            "total_positions": len(positions),
            "total_value": total_value,
            "total_pnl": total_pnl
        })

    @health_app.get("/sentiment")
    async def get_sentiment():
        """Get current sentiment cache from crawler recommendations"""
        if _engine is None:
            return JSONResponse(content={"symbols": [], "updated_at": None})

        cache = getattr(_engine, "_sentiment_cache", {})
        ttl_at = getattr(_engine, "_sentiment_cache_ts", None)
        symbols = [
            {"symbol": sym, "positive_prob": float(prob)}
            for sym, prob in sorted(cache.items(), key=lambda x: x[1], reverse=True)
        ]
        return JSONResponse(content={
            "symbols": symbols,
            "count": len(symbols),
            "updated_at": ttl_at.isoformat() if ttl_at else None,
        })

    # =====================================
    # Risk Guardrails Endpoints
    # =====================================
    
    @health_app.get("/risk/status")
    async def get_risk_status():
        """Get all risk guardrail statuses"""
        result = {
            "kill_switch": {
                "enabled": True,
                "status": "ACTIVE",
                "trading_allowed": True,
                "daily_loss_limit": 0,
                "daily_loss_limit_percentage": 3.0,
                "daily_total_pnl": 0,
                "remaining_loss_budget": 0,
                "events_count": 0,
            },
            "mdd_protection": {
                "enabled": False,
                "status": "NORMAL",
                "trading_allowed": True,
                "mdd_threshold_percentage": 20.0,
                "warning_threshold_percentage": 15.0,
                "current_drawdown": 0,
                "max_drawdown": 0,
                "peak_balance": 0,
                "current_balance": 0,
                "recovery_percentage": 0,
            },
            "fat_finger": {
                "enabled": False,
                "max_order_value": 50000000,
                "max_order_quantity": 1000,
                "max_order_percentage": 20.0,
                "max_orders_per_minute": 10,
                "total_validations": 0,
                "rejected_orders": 0,
                "warning_orders": 0,
                "approval_rate": 100,
            },
            "slippage_control": {
                "enabled": False,
                "max_slippage_pct": 0.5,
                "action": "CONVERT_TO_LIMIT",
                "total_orders": 0,
                "slippage_events_count": 0,
                "average_slippage_pct": 0,
            },
        }

        # Merge real kill switch data from engine if available
        if _engine is not None and hasattr(_engine, 'kill_switch') and _engine.kill_switch is not None:
            try:
                ks = _engine.kill_switch
                stats = ks.get_statistics()
                result["kill_switch"] = {
                    "enabled": True,
                    "status": stats.get("status", "ACTIVE"),
                    "trading_allowed": stats.get("trading_allowed", True),
                    "daily_loss_limit": float(stats.get("loss_limit", 0)),
                    "daily_loss_limit_percentage": 3.0,
                    "daily_total_pnl": float(stats.get("daily_total_pnl", 0)),
                    "remaining_loss_budget": float(stats.get("remaining_loss_budget", 0)),
                    "events_count": stats.get("kill_switch_events_count", 0),
                }
            except Exception:
                pass  # Fall back to defaults

        return JSONResponse(content=result)

    # =====================================
    # Position Sizing Calculator (Kelly Criterion)
    # =====================================

    @health_app.post("/position-sizing/calculate")
    async def calculate_position_size(request: Request):
        """
        켈리 공식 기반 포지션 사이징 계산

        Body:
            win_rate: 승률 (0~100)
            risk_reward_ratio: 손익비 (평균 수익 / 평균 손실)
            account_balance: 계좌 잔고 (원)
            kelly_mode: "full" | "half" | "quarter" (기본: "half")
        """
        from tradingbot.app.services.position_sizing import (
            KellyCriterionCalculator,
            KellyConfig,
            KellyMode,
            TradingStatistics,
        )
        from decimal import Decimal

        try:
            body = await request.json()
        except Exception:
            return JSONResponse(
                status_code=400,
                content={"error": "Invalid JSON body"},
            )

        win_rate = float(body.get("win_rate", 0))
        risk_reward_ratio = float(body.get("risk_reward_ratio", 0))
        account_balance = float(body.get("account_balance", 10_000_000))
        kelly_mode_str = body.get("kelly_mode", "half")

        if win_rate <= 0 or win_rate > 100:
            return JSONResponse(
                status_code=400,
                content={"error": "win_rate must be between 0 and 100"},
            )
        if risk_reward_ratio <= 0:
            return JSONResponse(
                status_code=400,
                content={"error": "risk_reward_ratio must be positive"},
            )

        # Map mode string to enum
        mode_map = {
            "full": KellyMode.FULL,
            "half": KellyMode.HALF,
            "quarter": KellyMode.QUARTER,
        }
        kelly_mode = mode_map.get(kelly_mode_str, KellyMode.HALF)

        config = KellyConfig(
            mode=kelly_mode,
            min_position_size=0.01,
            max_position_size=0.25,
            min_trades_required=0,  # Allow manual input without trade history
        )
        calculator = KellyCriterionCalculator(config=config)

        # Calculate raw Kelly fraction
        kelly_fraction = calculator.calculate_kelly_fraction(win_rate, risk_reward_ratio)

        # Apply mode multiplier
        mode_multiplier = {
            KellyMode.FULL: 1.0,
            KellyMode.HALF: 0.5,
            KellyMode.QUARTER: 0.25,
        }
        recommended_size = kelly_fraction * mode_multiplier.get(kelly_mode, 0.5)
        actual_size = max(config.min_position_size, min(config.max_position_size, recommended_size))
        capital_to_risk = account_balance * actual_size

        # Confidence heuristic
        if win_rate >= 55 and risk_reward_ratio >= 1.5:
            confidence = "high"
        elif win_rate >= 45 and risk_reward_ratio >= 1.0:
            confidence = "medium"
        else:
            confidence = "low"

        # Calculate all 3 modes for comparison
        comparison = {}
        for mode_name, multiplier in [("full", 1.0), ("half", 0.5), ("quarter", 0.25)]:
            rec = kelly_fraction * multiplier
            act = max(config.min_position_size, min(config.max_position_size, rec))
            comparison[mode_name] = {
                "recommended_size_pct": round(rec * 100, 2),
                "actual_size_pct": round(act * 100, 2),
                "capital_to_risk": round(account_balance * act),
            }

        # Edge: expected value per unit risked
        p = win_rate / 100
        q = 1 - p
        edge = (p * risk_reward_ratio - q) / risk_reward_ratio if risk_reward_ratio > 0 else 0

        return JSONResponse(content={
            "kelly_fraction": round(kelly_fraction, 6),
            "recommended_size_pct": round(recommended_size * 100, 2),
            "actual_size_pct": round(actual_size * 100, 2),
            "capital_to_risk": round(capital_to_risk),
            "win_rate": round(win_rate, 2),
            "risk_reward_ratio": round(risk_reward_ratio, 4),
            "confidence_level": confidence,
            "kelly_mode": kelly_mode_str,
            "edge": round(edge, 4),
            "comparison": comparison,
        })

    # =====================================
    # Algorithmic Execution Simulation
    # =====================================

    @health_app.get("/execution/algorithms")
    async def list_algorithms():
        """사용 가능한 알고리즘 실행 엔진 목록"""
        return JSONResponse(content={
            "algorithms": [
                {
                    "id": "twap",
                    "name": "TWAP (Time-Weighted Average Price)",
                    "description": "주문을 시간 균등 분할하여 시장 충격 최소화",
                    "params": ["duration_minutes", "interval_minutes", "randomize"],
                },
                {
                    "id": "vwap",
                    "name": "VWAP (Volume-Weighted Average Price)",
                    "description": "거래량 프로필 기반으로 주문 분배 (U자형 곡선)",
                    "params": ["duration_minutes", "interval_minutes"],
                },
                {
                    "id": "iceberg",
                    "name": "Iceberg (빙산 주문)",
                    "description": "전체 물량 중 일부만 노출, 체결 시 자동 보충",
                    "params": ["visible_quantity", "randomize_visible"],
                },
                {
                    "id": "smart",
                    "name": "Smart Order Router (자동 선택)",
                    "description": "주문 크기와 긴급도에 따라 최적 알고리즘 자동 선택",
                    "params": ["avg_daily_volume", "urgency"],
                },
            ]
        })

    @health_app.post("/execution/simulate")
    async def simulate_execution(request: Request):
        """
        알고리즘 실행 시뮬레이션 -- 슬라이스 주문 생성

        Body:
            algorithm: "twap" | "vwap" | "iceberg" | "smart"
            symbol: 종목 코드
            side: "BUY" | "SELL"
            total_quantity: 총 수량
            current_price: 현재가
            duration_minutes: 실행 기간 (분) -- twap/vwap
            interval_minutes: 슬라이스 간격 (분) -- twap/vwap
            visible_quantity: 노출 수량 -- iceberg
            avg_daily_volume: 평균 일 거래량 -- smart
            urgency: "LOW" | "NORMAL" | "HIGH" -- smart
            randomize: 수량 랜덤화 여부
        """
        from shared.execution import TWAPExecutor, VWAPExecutor, IcebergExecutor, SmartOrderRouter
        import decimal
        from decimal import Decimal
        from datetime import datetime

        try:
            body = await request.json()
        except Exception:
            return JSONResponse(status_code=400, content={"error": "Invalid JSON body"})

        algorithm = body.get("algorithm", "twap")
        symbol = body.get("symbol", "005930")
        side = body.get("side", "BUY")
        try:
            total_quantity = int(body.get("total_quantity", 100))
            raw_price = body.get("current_price", 70000)
            if raw_price is None or raw_price == "":
                raw_price = 70000
            current_price = Decimal(str(raw_price))
        except (ValueError, decimal.InvalidOperation):
            return JSONResponse(status_code=400, content={"error": "Invalid total_quantity or current_price"})
        start_time = datetime.now(KST)

        if total_quantity <= 0:
            return JSONResponse(status_code=400, content={"error": "total_quantity must be positive"})

        try:
            executor = None
            algo_name = algorithm

            if algorithm == "twap":
                duration = int(body.get("duration_minutes", 30))
                interval = int(body.get("interval_minutes", 5))
                randomize = bool(body.get("randomize", False))
                executor = TWAPExecutor(total_quantity, duration, interval, randomize=randomize)
                algo_name = "TWAP"

            elif algorithm == "vwap":
                duration = int(body.get("duration_minutes", 120))
                interval = int(body.get("interval_minutes", 10))
                executor = VWAPExecutor(total_quantity, duration, interval_minutes=interval)
                algo_name = "VWAP"

            elif algorithm == "iceberg":
                visible = int(body.get("visible_quantity", max(1, total_quantity // 10)))
                randomize = bool(body.get("randomize_visible", True))
                executor = IcebergExecutor(total_quantity, visible, randomize_visible=randomize)
                algo_name = "Iceberg"

            elif algorithm == "smart":
                adv = int(body.get("avg_daily_volume", 1_000_000))
                urgency = body.get("urgency", "NORMAL")
                router = SmartOrderRouter()
                executor = router.select_algorithm(total_quantity, adv, urgency)
                if isinstance(executor, TWAPExecutor):
                    algo_name = "TWAP (Smart)"
                elif isinstance(executor, VWAPExecutor):
                    algo_name = "VWAP (Smart)"
                elif isinstance(executor, IcebergExecutor):
                    algo_name = "Iceberg (Smart)"
                else:
                    algo_name = "Smart"
            else:
                return JSONResponse(status_code=400, content={"error": f"Unknown algorithm: {algorithm}"})

            slices = executor.generate_orders(symbol, side, current_price, start_time)

            total_value = sum(float(s.price or current_price) * s.quantity for s in slices)

            return JSONResponse(content={
                "algorithm": algo_name,
                "symbol": symbol,
                "side": side,
                "total_quantity": total_quantity,
                "current_price": float(current_price),
                "num_slices": len(slices),
                "total_estimated_value": round(total_value),
                "slices": [
                    {
                        "slice_number": s.slice_number,
                        "total_slices": s.total_slices,
                        "quantity": s.quantity,
                        "price": float(s.price) if s.price else None,
                        "order_type": s.order_type,
                        "execution_time": s.execution_time.isoformat(),
                    }
                    for s in slices
                ],
            })
        except Exception as e:
            return JSONResponse(status_code=500, content={"error": str(e)})
    
    # =====================================
    # Run Server
    # =====================================
    
    # Run server in background
    config = uvicorn.Config(
        health_app,
        host="0.0.0.0",
        port=8001,
        log_level="error"  # Minimize health server logs
    )
    server = uvicorn.Server(config)
    
    logger.info("Trading Bot API server starting on port 8001 (internal)")
    await server.serve()


def parse_args():
    """
    Parse command-line arguments
    
    Returns:
        Parsed arguments with validation
    """
    parser = argparse.ArgumentParser(
        description="KIS Trading Bot - IMPORTANT_PROJECT_GOAL.md 구조",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run with default strategy
  python tradingbot/main.py
  
  # Run with specific strategy and symbols
  python tradingbot/main.py --strategy MovingAverage --symbols 005930,000660
  
  # Run with custom capital
  python tradingbot/main.py --capital 10000000 --symbols 005930
        """
    )
    
    parser.add_argument(
        '--strategy',
        type=str,
        default='MovingAverage',
        choices=['MovingAverage', 'RSI', 'MACD', 'Bollinger'],
        help='Trading strategy to use (default: MovingAverage)'
    )
    
    parser.add_argument(
        '--symbols',
        type=str,
        help='Comma-separated list of stock codes to trade (e.g., 005930,000660)'
    )
    
    parser.add_argument(
        '--capital',
        type=float,
        help='Initial capital amount (KRW). Overrides config setting.'
    )
    
    parser.add_argument(
        '--log-level',
        type=str,
        default='INFO',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
        help='Logging level (default: INFO)'
    )

    parser.add_argument(
        '--auto-start',
        action='store_true',
        default=False,
        help='Auto-start trading engine on boot (default: wait for /control/start API call)'
    )

    args = parser.parse_args()
    
    # Validation
    if args.capital is not None and args.capital <= 0:
        parser.error("--capital must be a positive number")
    
    return args


def initialize_bot(
    strategy_name: str,
    symbols: Optional[List[str]] = None,
    capital: Optional[float] = None
) -> TradingEngine:
    """
    Initialize and configure the trading bot.

    Args:
        strategy_name: Name of the strategy to use
        symbols: List of stock codes to trade
        capital: Initial capital (overrides config)

    Returns:
        Fully initialised TradingEngine instance
    """
    logger.info(
        "Initializing trading bot...",
        strategy=strategy_name,
        symbols=symbols,
        capital=capital
    )

    # Validate strategy
    if not strategy_name:
        raise ValueError("Strategy name cannot be empty")

    # Validate symbols
    if symbols:
        for symbol in symbols:
            if not symbol.isdigit() or len(symbol) != 6:
                logger.warning(
                    f"Symbol '{symbol}' may be invalid. Expected 6-digit stock code."
                )

    # Log configuration
    logger.info(
        "Bot configuration validated",
        symbol_count=len(symbols) if symbols else 0
    )

    engine = TradingEngine(
        strategy_name=strategy_name,
        symbols=symbols or [],
        initial_capital=capital or 10_000_000.0,
    )

    logger.info("Bot initialization complete -- TradingEngine created")
    return engine


def setup_signal_handlers():
    """
    Set up signal handlers for graceful shutdown
    
    Handles:
    - SIGTERM: Kubernetes/Docker graceful shutdown (10s grace period by default)
    - SIGINT: Ctrl+C from terminal
    
    Graceful Shutdown Procedure:
    1. Stop accepting new orders
    2. Wait for pending orders to complete (max 30s)
    3. Close active positions (or hold based on config)
    4. Flush logs and save state
    5. Exit cleanly
    """
    def signal_handler(sig, frame):
        sig_name = signal.Signals(sig).name
        logger.warning(
            f"[WARN]  Received {sig_name} signal - initiating graceful shutdown",
            pending_orders=bot_status.get("pending_orders", 0),
            active_positions=bot_status.get("active_positions", 0)
        )
        shutdown_event.set()
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    logger.debug("Signal handlers registered (SIGTERM, SIGINT) with graceful shutdown")


async def _check_active_strategy() -> Optional[tuple]:
    """Check DB for an ACTIVE strategy and resolve its trading symbols.

    Resolution order:
    1. Strategy's own symbols (if non-empty)
    2. Owner's default watchlist symbols (관심 종목)
    3. None (engine will auto-load from stocks table)

    Returns:
        (strategy_type, symbols_list) or None if no active strategy.
    """
    from sqlalchemy import text as sa_text
    from shared.database.session import get_session_factory

    sf = get_session_factory()
    async with sf() as sess:
        # Find the first enabled + ACTIVE strategy
        row = (await sess.execute(sa_text(
            "SELECT id, strategy_type, symbols, account_id "
            "FROM strategies "
            "WHERE status = 'ACTIVE' AND is_enabled = true "
            "ORDER BY updated_at DESC LIMIT 1"
        ))).fetchone()

        if not row:
            return None

        strategy_id, strategy_type, symbols_json, account_id = row

        # 1) Use strategy's own symbols if non-empty
        import json
        symbols = []
        if symbols_json:
            if isinstance(symbols_json, str):
                symbols = json.loads(symbols_json)
            elif isinstance(symbols_json, list):
                symbols = symbols_json

        if symbols:
            logger.info("Using strategy's own symbols: %s", symbols[:10])
            return (strategy_type, symbols)

        # 2) Resolve owner's default watchlist (관심 종목)
        user_row = (await sess.execute(sa_text(
            "SELECT user_id FROM accounts WHERE id = :account_id"
        ), {"account_id": account_id})).fetchone()

        if user_row:
            user_id = user_row[0]
            watchlist_symbols = (await sess.execute(sa_text(
                "SELECT wi.symbol FROM watchlist_items wi "
                "JOIN watchlists w ON w.watchlist_id = wi.watchlist_id "
                "WHERE w.user_id = :user_id AND w.is_default = true "
                "ORDER BY wi.sort_order, wi.added_at"
            ), {"user_id": user_id})).fetchall()

            if watchlist_symbols:
                symbols = [r[0] for r in watchlist_symbols]
                logger.info(
                    "Using owner's watchlist symbols (%d): %s",
                    len(symbols), symbols[:10],
                )
                return (strategy_type, symbols)

        # 3) No symbols found — engine will auto-load from stocks table
        logger.info("No symbols in strategy or watchlist — engine will auto-load")
        return (strategy_type, [])


async def main():
    """
    Main entry point

    The bot does NOT auto-start trading on container startup.
    It only starts the health/control HTTP server and waits for
    an explicit /control/start API call (from the frontend UI).

    Orchestrates:
    1. Health check + control server startup
    2. Wait for shutdown signal (SIGTERM/SIGINT)
    3. Graceful shutdown
    """
    # Parse args (used only when explicitly starting via CLI --auto-start flag)
    args = parse_args()

    # Setup signal handlers
    setup_signal_handlers()

    # Start health/control server in background
    health_task = asyncio.create_task(start_health_server())

    bot_status["status"] = "idle"
    logger.info(
        "[OK] Trading bot service ready -- waiting for /control/start from UI",
    )

    try:
        global _engine

        # Auto-recover: if a strategy is ACTIVE in the DB, start the engine
        # automatically so the bot doesn't stay idle after container restart.
        if not args.auto_start:
            try:
                auto_strategy = await _check_active_strategy()
                if auto_strategy:
                    strategy_type, target_symbols = auto_strategy
                    logger.info(
                        "Active strategy found in DB -- auto-starting engine",
                        strategy_type=strategy_type,
                        symbols=target_symbols[:5],
                    )
                    bot_engine = initialize_bot(
                        strategy_name=strategy_type,
                        symbols=target_symbols or None,
                    )
                    _engine = bot_engine
                    await bot_engine.start()
                    bot_status["status"] = "running"
                    bot_status["strategy"] = strategy_type
                    bot_status["symbols"] = target_symbols
                    engine_st = bot_engine.get_status()
                    bot_status["mode"] = engine_st.get("mode")
                    bot_status["active_positions"] = engine_st.get("active_positions", 0)
                    bot_status["pending_orders"] = engine_st.get("pending_orders", 0)
                    logger.info("[OK] Bot auto-started from active DB strategy.")
            except Exception as exc:
                logger.warning("Auto-recovery check failed (non-fatal): %s", exc)

        # Auto-start only when explicitly requested via CLI flag
        if args.auto_start:
            logger.info("--auto-start flag detected, starting engine automatically")
            symbols = None
            if args.symbols:
                symbols = [s.strip() for s in args.symbols.split(',')]
            bot_engine = initialize_bot(
                strategy_name=args.strategy,
                symbols=symbols,
            )
            _engine = bot_engine
            await bot_engine.start()
            bot_status["status"] = "running"
            bot_status["strategy"] = args.strategy
            bot_status["symbols"] = symbols or []
            engine_st = bot_engine.get_status()
            bot_status["mode"] = engine_st.get("mode")
            bot_status["active_positions"] = engine_st.get("active_positions", 0)
            bot_status["pending_orders"] = engine_st.get("pending_orders", 0)
            logger.info("[OK] Bot auto-started via CLI flag.")

        # Keep process alive until shutdown signal
        await shutdown_event.wait()

        logger.warning("Shutdown signal received - beginning graceful shutdown sequence")
        bot_status["status"] = "stopping"

        # Graceful shutdown of engine if it was started
        if _engine is not None:
            shutdown_start = asyncio.get_event_loop().time()

            logger.info("Step 1/4: Stopping new order acceptance")
            await _engine.stop()

            logger.info(
                "Step 2/4: Waiting for pending orders to complete",
                pending_count=bot_status.get("pending_orders", 0),
                timeout_seconds=shutdown_timeout,
            )
            pending_check_count = 0
            while bot_status.get("pending_orders", 0) > 0 and pending_check_count < shutdown_timeout:
                await asyncio.sleep(1)
                pending_check_count += 1

            positions = _engine.get_positions()
            logger.info("Step 3/4: Handling active positions", position_count=len(positions))
            if positions:
                logger.info(f"Preserving {len(positions)} position(s) for next session")

            logger.info("Step 4/4: Final cleanup")
            _engine = None

            shutdown_duration = asyncio.get_event_loop().time() - shutdown_start
            logger.info(
                "[OK] Graceful shutdown completed",
                duration_seconds=round(shutdown_duration, 2),
            )

        bot_status["status"] = "stopped"

    except KeyboardInterrupt:
        logger.info("Bot stopped by user (Ctrl+C)")
        bot_status["status"] = "stopped"
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        bot_status["status"] = "error"
        sys.exit(1)
    except Exception as e:
        logger.error("Bot failed with unexpected error", error=str(e), exc_info=True)
        bot_status["status"] = "error"
        sys.exit(1)
    finally:
        # Cancel health server
        health_task.cancel()
        try:
            await health_task
        except asyncio.CancelledError:
            logger.debug("Health server cancelled")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot terminated")
        sys.exit(0)
