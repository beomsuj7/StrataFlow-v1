"""
Request/Response Schemas
Pydantic models for API request and response validation
"""
from decimal import Decimal
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from shared.core.config import OrderType, OrderSide, OrderStatus


# =====================================
# Order Validation Schemas (imported from service)
# =====================================

from app.application.services.order_validation import (
    OrderValidationRequest,
    OrderValidationResponse,
    ValidationResult
)
from shared.core.timezone import KST


# =====================================
# Market Status Schemas (imported from service)
# =====================================

from app.application.services.market_status import (
    MarketStatusResponse,
    MarketPhase,
    MarketType
)


# =====================================
# Order Schemas
# =====================================

class OrderCreateRequest(BaseModel):
    """Request schema for placing an order"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "side": "BUY",
                "quantity": 10,
                "price": 70000,
                "order_type": "LIMIT",
                "strategy_id": "momentum_v1"
            }
        },
    )

    symbol: str = Field(..., min_length=6, max_length=6, description="6-digit stock code")
    side: OrderSide = Field(..., description="BUY or SELL")
    quantity: int = Field(..., gt=0, description="Number of shares")
    price: Optional[Decimal] = Field(None, gt=0, description="Price per share (None for market orders)")
    order_type: OrderType = Field(OrderType.MARKET, description="Order type")
    strategy_id: Optional[str] = Field(None, description="Strategy identifier")
    stop_price: Optional[Decimal] = Field(None, gt=0, description="Trigger price for STOP/STOP_LIMIT orders")
    stop_loss: Optional[Decimal] = Field(None, gt=0, description="Stop-loss price")
    take_profit: Optional[Decimal] = Field(None, gt=0, description="Take-profit price")
    
    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v):
        if not v.isdigit():
            raise ValueError("Symbol must be 6 digits")
        return v


class OrderModifyRequest(BaseModel):
    """Request schema for modifying a pending order (정정주문)"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "quantity": 5,
                "price": 72000,
                "order_type": "LIMIT"
            }
        },
    )

    quantity: Optional[int] = Field(None, gt=0, description="New quantity")
    price: Optional[Decimal] = Field(None, gt=0, description="New price")
    order_type: Optional[OrderType] = Field(None, description="New order type")


class OrderResponse(BaseModel):
    """Response schema for order data"""
    
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "ord_123456789",
                "account_id": "acc_123",
                "symbol": "005930",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 10,
                "filled_quantity": 10,
                "price": 70000,
                "average_fill_price": 69950,
                "status": "FILLED",
                "broker_order_id": "KIS_ORD_123",
                "rejection_reason": None,
                "strategy_id": "momentum_v1",
                "trade_rationale": "Strong momentum signal detected: 20-day MA crossed above 50-day MA with increasing volume. RSI at 65 indicates bullish momentum without overbought conditions.",
                "created_at": "2024-01-01T10:00:00Z",
                "updated_at": "2024-01-01T10:00:05Z"
            }
        },
    )

    id: str
    account_id: str
    symbol: str
    side: str
    order_type: str
    quantity: int
    filled_quantity: int
    price: Optional[Decimal]
    average_fill_price: Optional[Decimal]
    status: str
    broker_order_id: Optional[str]
    rejection_reason: Optional[str]
    strategy_id: Optional[str]
    trade_rationale: Optional[str] = Field(None, description="AI-generated explanation for the trade")
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    stock_name: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime]

    @field_serializer('price', 'average_fill_price', 'stop_loss', 'take_profit')
    @classmethod
    def serialize_decimal(cls, v: Optional[Decimal], _info) -> Optional[float]:
        return float(v) if v is not None else None


# =====================================
# Market Data Schemas
# =====================================

class QuoteResponse(BaseModel):
    """Response schema for market quote"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "timestamp": "2024-01-01T10:00:00Z",
                "bid_price": 69900,
                "bid_size": 1000,
                "ask_price": 70000,
                "ask_size": 500,
                "last_price": 69950,
                "last_size": 100
            }
        },
    )

    symbol: str
    timestamp: datetime
    bid_price: Decimal
    bid_size: int
    ask_price: Decimal
    ask_size: int
    last_price: Optional[Decimal]
    last_size: Optional[int]

    @field_serializer('bid_price', 'ask_price', 'last_price')
    @classmethod
    def serialize_decimal(cls, v: Optional[Decimal], _info) -> Optional[float]:
        return float(v) if v is not None else None


class CandleResponse(BaseModel):
    """Response schema for OHLCV candle"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "timestamp": "2024-01-01T00:00:00Z",
                "timeframe": "D",
                "open": 70000,
                "high": 71000,
                "low": 69000,
                "close": 70500,
                "volume": 10000000
            }
        },
    )

    symbol: str
    timestamp: datetime
    timeframe: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int

    @field_serializer('open', 'high', 'low', 'close')
    @classmethod
    def serialize_decimal(cls, v: Decimal, _info) -> float:
        return float(v)


class HistoricalDataRequest(BaseModel):
    """Request schema for historical data"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "start_date": "20240101",
                "end_date": "20240131",
                "timeframe": "D"
            }
        },
    )

    symbol: str = Field(..., min_length=6, max_length=6, description="6-digit stock code")
    start_date: Optional[str] = Field(None, pattern=r"^\d{8}$", description="Start date (YYYYMMDD)")
    end_date: Optional[str] = Field(None, pattern=r"^\d{8}$", description="End date (YYYYMMDD)")
    timeframe: str = Field("D", pattern=r"^(1m|5m|15m|30m|1h|[DWM])$", description="1m/5m/15m/30m=minute, 1h=hourly, D=daily, W=weekly, M=monthly")
    limit: Optional[int] = Field(None, ge=1, le=10000, description="Max number of candles to return")


# =====================================
# Account Schemas
# =====================================

# (AccountBalanceResponse removed - unused)


# =====================================
# Error Response Schemas
# =====================================

class ErrorResponse(BaseModel):
    """Generic error response"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "error_code": "ORDER_VALIDATION_ERROR",
                "message": "Invalid stock code: must be 6 digits",
                "details": {"symbol": "12345"},
                "timestamp": "2024-01-01T10:00:00Z"
            }
        },
    )

    error_code: str
    message: str
    details: Optional[dict] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(KST))


# =====================================
# Generic Response Schemas
# =====================================

class SuccessResponse(BaseModel):
    """Generic success response"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "message": "Order placed successfully",
                "data": {"order_id": "ord_123"}
            }
        },
    )

    success: bool = True
    message: str
    data: Optional[dict] = None


class HealthCheckResponse(BaseModel):
    """Health check response"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "timestamp": "2024-01-01T10:00:00Z",
                "services": {
                    "database": "connected",
                    "redis": "connected",
                    "kis_api": "authenticated"
                }
            }
        },
    )

    status: str = "healthy"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(KST))
    services: dict = Field(default_factory=dict)


# =====================================
# Stock Data Schemas
# =====================================

class StockSummaryResponse(BaseModel):
    """Response schema for stock summary"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "name": "Samsung Electronics",
                "price": 70000.0,
                "change": 1000.0,
                "changePercent": 1.45,
                "volume": 10000000,
                "marketCap": 400000000000000.0
            }
        },
    )

    symbol: str
    name: str
    price: float
    change: float
    changePercent: float
    volume: int
    marketCap: Optional[float] = None
    stockType: Optional[str] = None
    market: Optional[str] = None


class StockQuoteResponse(BaseModel):
    """Response schema for detailed stock quote"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "name": "Samsung Electronics",
                "price": 70000.0,
                "open": 69000.0,
                "high": 71000.0,
                "low": 68500.0,
                "close": 70000.0,
                "previousClose": 69000.0,
                "change": 1000.0,
                "changePercent": 1.45,
                "volume": 10000000,
                "avgVolume": 8000000,
                "marketCap": 400000000000000.0,
                "pe": 15.5,
                "eps": 4516.0,
                "dividend": 1444.0,
                "dividendYield": 2.06,
                "week52High": 75000.0,
                "week52Low": 55000.0,
                "timestamp": "2024-01-01T15:30:00Z"
            }
        },
    )

    symbol: str
    name: str
    price: float
    open: float
    high: float
    low: float
    close: float
    previousClose: float
    change: float
    changePercent: float
    volume: int
    avgVolume: int
    marketCap: Optional[float] = None
    pe: Optional[float] = None
    eps: Optional[float] = None
    dividend: Optional[float] = None
    dividendYield: Optional[float] = None
    week52High: float
    week52Low: float
    timestamp: str


class StockIndicatorsResponse(BaseModel):
    """Response schema for stock technical indicators"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "timestamp": "2024-01-01T15:30:00Z",
                "sma_5": 70500.0,
                "sma_20": 69000.0,
                "sma_60": 67000.0,
                "ema_12": 70200.0,
                "ema_26": 68500.0,
                "rsi": 65.5,
                "macd": 1700.0,
                "macd_signal": 1500.0,
                "macd_hist": 200.0,
                "bb_upper": 72000.0,
                "bb_middle": 70000.0,
                "bb_lower": 68000.0,
                "volume_sma": 8500000.0,
                "atr": 1200.0
            }
        },
    )

    symbol: str
    timestamp: str
    sma_5: Optional[float] = None
    sma_20: Optional[float] = None
    sma_60: Optional[float] = None
    ema_12: Optional[float] = None
    ema_26: Optional[float] = None
    rsi: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_hist: Optional[float] = None
    bb_upper: Optional[float] = None
    bb_middle: Optional[float] = None
    bb_lower: Optional[float] = None
    volume_sma: Optional[float] = None
    atr: Optional[float] = None


class StockSearchResponse(BaseModel):
    """Response schema for stock search results"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "name": "Samsung Electronics",
                "market": "KOSPI",
                "type": "stock",
                "score": 0.95
            }
        },
    )

    symbol: str
    name: str
    market: str
    type: str
    score: float


# =====================================
# Market Data Schemas (Extended)
# =====================================

class MarketIndexResponse(BaseModel):
    """Response schema for market index"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "KOSPI",
                "code": "KS11",
                "value": 2500.50,
                "change": 15.75,
                "changePercent": 0.63,
                "timestamp": "2024-01-01T15:30:00Z"
            }
        },
    )

    name: str
    code: str
    value: float
    change: float
    changePercent: float
    timestamp: str


class MarketSentimentResponse(BaseModel):
    """Response schema for market sentiment"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "overall": "bullish",
                "bullishPercent": 55.0,
                "bearishPercent": 25.0,
                "neutralPercent": 20.0,
                "updatedAt": "2024-01-01T15:30:00Z"
            }
        },
    )

    overall: str  # bullish, bearish, neutral
    bullishPercent: float
    bearishPercent: float
    neutralPercent: float
    fearGreedIndex: Optional[int] = None
    vix: Optional[float] = None
    updatedAt: str


class MarketOverviewResponse(BaseModel):
    """Response schema for market overview"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "indices": [
                    {
                        "name": "KOSPI",
                        "code": "KS11",
                        "value": 2500.50,
                        "change": 15.75,
                        "changePercent": 0.63,
                        "timestamp": "2024-01-01T15:30:00Z"
                    }
                ],
                "topGainers": [],
                "topLosers": [],
                "mostActive": [],
                "sentiment": {
                    "overall": "bullish",
                    "bullishPercent": 55.0,
                    "bearishPercent": 25.0,
                    "neutralPercent": 20.0,
                    "updatedAt": "2024-01-01T15:30:00Z"
                },
                "updatedAt": "2024-01-01T15:30:00Z"
            }
        },
    )

    indices: List[MarketIndexResponse]
    topGainers: List[StockSummaryResponse]
    topLosers: List[StockSummaryResponse]
    mostActive: List[StockSummaryResponse]
    sentiment: MarketSentimentResponse
    updatedAt: str


# =====================================
# Strategy Schemas
# =====================================

class StrategyConfigRequest(BaseModel):
    """Request schema for strategy configuration"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Momentum Strategy",
                "type": "momentum",
                "description": "Buy stocks with strong upward momentum",
                "symbols": ["005930", "000660"],
                "parameters": {
                    "rsi_threshold": 70,
                    "lookback_days": 20
                },
                "riskLimits": {
                    "maxPositionSize": 10000000,
                    "maxTotalExposure": 50000000,
                    "stopLossPercent": 5.0
                }
            }
        },
    )

    name: str = Field(..., min_length=1, max_length=100)
    type: str = Field(..., description="Strategy type (e.g., 'momentum', 'mean_reversion')")
    description: Optional[str] = None
    symbols: List[str] = Field(default_factory=list, description="List of stock symbols (empty = auto-select)")
    parameters: dict = Field(default_factory=dict, description="Strategy parameters")
    riskLimits: dict = Field(default_factory=dict, description="Risk management limits")


class StrategyUpdateRequest(BaseModel):
    """Request schema for partial strategy update (PUT with optional fields)"""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    type: Optional[str] = Field(None, description="Strategy type")
    description: Optional[str] = None
    symbols: Optional[List[str]] = Field(None, description="List of stock symbols")
    parameters: Optional[dict] = Field(None, description="Strategy parameters")
    riskLimits: Optional[dict] = Field(None, description="Risk management limits")


class StrategyConfigResponse(BaseModel):
    """Response schema for strategy configuration"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "strat_123456",
                "name": "Momentum Strategy",
                "type": "momentum",
                "description": "Buy stocks with strong upward momentum",
                "status": "active",
                "symbols": ["005930", "000660"],
                "parameters": {
                    "rsi_threshold": 70,
                    "lookback_days": 20
                },
                "riskLimits": {
                    "maxPositionSize": 10000000,
                    "maxTotalExposure": 50000000,
                    "stopLossPercent": 5.0
                },
                "createdAt": "2024-01-01T10:00:00Z",
                "updatedAt": "2024-01-01T10:00:00Z"
            }
        },
    )

    id: str
    name: str
    type: str
    description: Optional[str] = None
    status: str  # active, paused, stopped, testing
    symbols: List[str]
    parameters: dict
    riskLimits: dict
    createdAt: str
    updatedAt: str


class StrategyPerformanceResponse(BaseModel):
    """Response schema for strategy performance"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "strategyId": "strat_123456",
                "totalTrades": 100,
                "winRate": 0.65,
                "profitLoss": 5000000.0,
                "profitLossPercent": 5.0,
                "sharpeRatio": 1.8,
                "maxDrawdown": -2.5,
                "avgWin": 150000.0,
                "avgLoss": -80000.0,
                "updatedAt": "2024-01-01T15:30:00Z"
            }
        },
    )

    strategyId: str
    totalTrades: int
    winRate: float
    profitLoss: float
    profitLossPercent: float
    sharpeRatio: float
    maxDrawdown: float
    avgWin: float
    avgLoss: float
    updatedAt: str


# =====================================
# Yield Curve / Macroeconomic Schemas
# =====================================

class YieldCurvePoint(BaseModel):
    """Single point on yield curve"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "maturity": "10Y",
                "yieldRate": 3.456,
                "changeFromPrevDay": 2.5
            }
        },
    )

    maturity: str = Field(..., description="Maturity period (1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, 10Y, 30Y)")
    yieldRate: float = Field(..., description="Yield rate in percentage (e.g., 3.5 for 3.5%)")
    changeFromPrevDay: Optional[float] = Field(None, description="Change from previous day in bps")


class YieldCurveResponse(BaseModel):
    """Yield curve data response"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "country": "KOR",
                "instrumentType": "TREASURY",
                "timestamp": "2024-01-01T15:00:00Z",
                "curve": [
                    {"maturity": "1Y", "yieldRate": 2.5, "changeFromPrevDay": 1.2},
                    {"maturity": "2Y", "yieldRate": 2.8, "changeFromPrevDay": 1.5},
                    {"maturity": "3Y", "yieldRate": 3.0, "changeFromPrevDay": 1.8},
                    {"maturity": "5Y", "yieldRate": 3.2, "changeFromPrevDay": 2.0},
                    {"maturity": "10Y", "yieldRate": 3.5, "changeFromPrevDay": 2.5},
                    {"maturity": "30Y", "yieldRate": 3.8, "changeFromPrevDay": 3.0}
                ],
                "spread_10y_2y": 0.7,
                "isInverted": False
            }
        },
    )

    country: str = Field(..., description="Country code (ISO 3166-1 alpha-3)")
    instrumentType: str = Field(..., description="Instrument type (TREASURY, CORPORATE, CD)")
    timestamp: str = Field(..., description="Data timestamp (ISO 8601)")
    curve: List[YieldCurvePoint] = Field(..., description="Yield curve points")
    spread_10y_2y: Optional[float] = Field(None, description="10Y-2Y spread (indicator of inversion)")
    isInverted: bool = Field(False, description="Whether curve is inverted (10Y < 2Y)")
