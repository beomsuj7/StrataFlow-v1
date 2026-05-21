# Backend API Reference — 완전 필드 명세

**Version**: 3.18.0 | **Updated**: 2026-05-20

> 모든 Request/Response의 **정확한 필드명과 타입**을 기재합니다.
> Base URL: `http://localhost:28001/api/v1`
> KIS API 필드 명세는 본 문서 하단 "KIS API 필드 명세" 섹션 참조.
> 엔드포인트 전체 목록(요약 표)은 [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) 참조.

---

## 1. Auth (`/auth`)

### POST `/auth/token`
- **Request** (form-data): `username: str`, `password: str`
- **Response** `TokenWithRefresh`:

| 필드명 | 타입 | 설명 |
|--------|------|------|
| `access_token` | `str` | JWT 액세스 토큰 |
| `refresh_token` | `str` | JWT 리프레시 토큰 |
| `token_type` | `str` | `"bearer"` |
| `expires_in` | `int` | 만료 시간(초) |

### POST `/auth/login`
- **Request** `LoginRequest`:

| 필드명 | 타입 | 필수 | 설명 |
|--------|------|------|------|
| `username` | `str` | ✅ | 사용자 ID |
| `password` | `str` | ✅ | 비밀번호 |

- **Response**: `TokenWithRefresh` (위와 동일)

### POST `/auth/refresh`
- **Request** `RefreshTokenRequest`:

| 필드명 | 타입 | 필수 |
|--------|------|------|
| `refresh_token` | `str` | ✅ |

- **Response** `Token`: `access_token: str`, `token_type: str`

### GET `/auth/me`
- **Response** `User`:

| 필드명 | 타입 |
|--------|------|
| `id` | `int` |
| `username` | `str` |
| `email` | `str \| None` |
| `full_name` | `str \| None` |
| `scopes` | `List[str]` |
| `is_active` | `bool` |
| `created_at` | `datetime` |

### POST `/auth/logout`
- **Request**: `authorization: str` (Header), `refresh_token: str | None` (Body)
- **Response**: `{"message": "Logged out successfully"}`

### POST `/auth/logout/all`
- **Response**: `{"message": "All sessions revoked"}`

### POST `/auth/register`
- **Request** `RegisterRequest`:

| 필드명 | 타입 | 필수 |
|--------|------|------|
| `username` | `str` | ✅ |
| `password` | `str` | ✅ |
| `email` | `str \| None` | ❌ |
| `full_name` | `str \| None` | ❌ |

- **Response** `RegisterResponse`: `id: int`, `username: str`, `message: str`

### POST `/auth/change-password`
- **Request** `ChangePasswordRequest`:

| 필드명 | 타입 | 필수 |
|--------|------|------|
| `current_password` | `str` | ✅ |
| `new_password` | `str` | ✅ |

- **Response**: `{"message": "Password changed"}`

### POST `/auth/forgot-password`
- **Request** `ForgotPasswordRequest`: `email: str`
- **Response**: `{"message": "Reset email sent"}`

### POST `/auth/reset-password`
- **Request** `ResetPasswordRequest`: `token: str`, `new_password: str`
- **Response**: `{"message": "Password reset"}`

### POST `/auth/verify-email`
- **Request** `VerifyEmailRequest`: `token: str`
- **Response**: `{"message": "Email verified"}`

### POST `/auth/resend-verification`
- **Request** `ResendVerificationRequest`: `email: str`
- **Response**: `{"message": "Verification sent"}`

---

## 2. Account (`/account`)

### POST `/account/sync`
- **Request** `AccountSyncRequest`:

| 필드명 | 타입 | 필수 | 설명 |
|--------|------|------|------|
| `account_number` | `str` | ✅ | 계좌번호 |
| `force_sync` | `bool` | ❌ (기본 false) | 강제 동기화 |
| `sync_positions` | `bool` | ❌ (기본 false) | 포지션 동기화 |

- **Response** `AccountSyncResponse`:

| 필드명 | 타입 |
|--------|------|
| `success` | `bool` |
| `account_number` | `str` |
| `timestamp` | `str` |
| `balance_updated` | `bool` |
| `balance_diff` | `BalanceDifference \| null` |
| `positions_synced` | `int` |
| `positions_updated` | `int` |
| `position_details` | `List[PositionSyncDetail]` |
| `warnings` | `List[str]` |
| `errors` | `List[str]` |

**BalanceDifference**: `previous_cash: float`, `current_cash: float`, `difference: float`, `difference_pct: float`

**PositionSyncDetail**: `symbol: str`, `local_quantity: int`, `external_quantity: int`, `synced: bool`, `updated: bool`

### GET `/account/{account_number}/balance`
- **Path**: `account_number: str`
- **Response**: `Dict[str, Any]` (KIS 잔고 raw 데이터)

### GET `/account/{account_number}/positions`
- **Path**: `account_number: str`
- **Query**: `include_closed: bool = false`
- **Response**: `List[Dict[str, Any]]`

---

## 3. Trading (`/trading`)

### POST `/trading/orders/validate`
- **Request** `OrderValidationRequest`:

| 필드명 | 타입 | 필수 |
|--------|------|------|
| `symbol` | `str` | ✅ |
| `side` | `OrderSide` | ✅ |
| `quantity` | `int` | ✅ |
| `price` | `float \| None` | ❌ |
| `order_type` | `OrderType` | ✅ |

- **Response** `OrderValidationResponse`:

| 필드명 | 타입 |
|--------|------|
| `is_valid` | `bool` |
| `errors` | `List[str]` |
| `warnings` | `List[str]` |
| `estimated_cost` | `float` |
| `estimated_fees` | `float` |
| `available_cash` | `float` |

### POST `/trading/orders`
- **Header**: `idempotency_key: str | None`
- **Request** `OrderCreateRequest`:

| 필드명 | 타입 | 필수 | 설명 |
|--------|------|------|------|
| `symbol` | `str` (6자리) | ✅ | 종목코드 |
| `side` | `OrderSide` (BUY/SELL) | ✅ | 매수/매도 |
| `quantity` | `int` (>0) | ✅ | 수량 |
| `price` | `Decimal \| None` | ❌ | 가격 (시장가는 None) |
| `order_type` | `OrderType` | ❌ (기본 MARKET) | MARKET/LIMIT/STOP/STOP_LIMIT |
| `strategy_id` | `str \| None` | ❌ | 전략 ID |
| `stop_price` | `Decimal \| None` | ❌ | 스탑 발동가 |
| `stop_loss` | `Decimal \| None` | ❌ | 손절가 |
| `take_profit` | `Decimal \| None` | ❌ | 익절가 |

- **Response** `OrderResponse`:

| 필드명 | 타입 |
|--------|------|
| `id` | `str` |
| `account_id` | `str` |
| `symbol` | `str` |
| `side` | `str` |
| `order_type` | `str` |
| `quantity` | `int` |
| `filled_quantity` | `int` |
| `price` | `Decimal \| null` |
| `average_fill_price` | `Decimal \| null` |
| `status` | `str` |
| `broker_order_id` | `str \| null` |
| `rejection_reason` | `str \| null` |
| `strategy_id` | `str \| null` |
| `trade_rationale` | `str \| null` |
| `stop_loss` | `Decimal \| null` |
| `take_profit` | `Decimal \| null` |
| `stock_name` | `str \| null` |
| `created_at` | `datetime` |
| `updated_at` | `datetime \| null` |

### PATCH `/trading/orders/{order_id}`
- **Path**: `order_id: str`
- **Request** `OrderModifyRequest`:

| 필드명 | 타입 | 필수 |
|--------|------|------|
| `quantity` | `int \| None` | ❌ |
| `price` | `Decimal \| None` | ❌ |
| `order_type` | `OrderType \| None` | ❌ |

- **Response**: `OrderResponse`

### DELETE `/trading/orders/{order_id}`
- **Path**: `order_id: str`
- **Query**: `quantity: int | None` (부분 취소)
- **Response** `SuccessResponse`: `success: bool`, `message: str`, `data: dict | null`

### GET `/trading/orders/{order_id}` → `OrderResponse`

### GET `/trading/orders`
- **Query**: `symbol: str | None`, `status: str | None`, `limit: int = 100` (1~500)
- **Response**: `List[OrderResponse]`

### POST `/trading/rebalance`
- **Request** `RebalancingRequest`:

| 필드명 | 타입 |
|--------|------|
| `target_allocations` | `List[{symbol: str, target_weight: float}]` |
| `account_number` | `str` |

- **Response** `RebalancingResponse`:

| 필드명 | 타입 |
|--------|------|
| `orders_to_execute` | `List[{symbol, action, quantity, current_weight, target_weight}]` |
| `total_estimated_cost` | `float` |
| `total_estimated_fees` | `float` |

### GET `/trading/journal`
- **Query**: `symbol: str | None`, `strategy: str | None`, `limit: int = 50` (1~500)
- **Response** `JournalListResponse`:

| 필드명 | 타입 |
|--------|------|
| `total` | `int` |
| `entries` | `List[JournalEntryResponse]` |

**JournalEntryResponse**:

| 필드명 | 타입 |
|--------|------|
| `id` | `int` |
| `entry_id` | `str` |
| `timestamp` | `str` |
| `symbol` | `str` |
| `side` | `str` |
| `quantity` | `int` |
| `price` | `float` |
| `strategy` | `str` |
| `status` | `str` |
| `notes` | `str \| null` |
| `realized_pnl` | `float \| null` |
| `pnl_percentage` | `float \| null` |
| `executed_price` | `float \| null` |
| `commission` | `float \| null` |
| `tax` | `float \| null` |
| `trigger_condition` | `str \| null` |
| `trigger_indicator_values` | `Dict[str, float] \| null` |
| `market_conditions` | `Dict[str, Any] \| null` |

### POST `/trading/journal`
- **Request** `JournalEntryCreate`:

| 필드명 | 타입 | 필수 |
|--------|------|------|
| `symbol` | `str` | ✅ |
| `side` | `"BUY" \| "SELL"` | ✅ |
| `quantity` | `int` | ✅ |
| `price` | `float` | ✅ |
| `strategy` | `str` | ✅ |
| `notes` | `str` | ❌ |
| `trigger_condition` | `str` | ❌ |
| `trigger_indicator_values` | `Dict[str, float]` | ❌ |
| `market_conditions` | `Dict[str, Any]` | ❌ |

### PATCH `/trading/journal/{entry_id}`
- **Request** `JournalEntryUpdate`: `notes: str?`, `realized_pnl: float?`, `pnl_percentage: float?`, `status: str?`, `executed_price: float?`, `commission: float?`, `tax: float?`

---

## 4. Market Data (`/market-data`)

### GET `/market-data/quote/{symbol}`
- **Query**: `use_cache: bool = true`
- **Response** `QuoteResponse`:

| 필드명 | 타입 |
|--------|------|
| `symbol` | `str` |
| `timestamp` | `datetime` |
| `bid_price` | `Decimal` |
| `bid_size` | `int` |
| `ask_price` | `Decimal` |
| `ask_size` | `int` |
| `last_price` | `Decimal \| null` |
| `last_size` | `int \| null` |

### POST `/market-data/historical`
- **Request** `HistoricalDataRequest`:

| 필드명 | 타입 | 필수 | 설명 |
|--------|------|------|------|
| `symbol` | `str` (6자리) | ✅ | 종목코드 |
| `start_date` | `str \| None` | ❌ | YYYYMMDD |
| `end_date` | `str \| None` | ❌ | YYYYMMDD |
| `timeframe` | `str` | ❌ (기본 "D") | 1m/5m/15m/30m/1h/D/W/M |
| `limit` | `int \| None` | ❌ | 1~10000 |

- **Response**: `List[CandleResponse]`

**CandleResponse**: `symbol: str`, `timestamp: datetime`, `timeframe: str`, `open: Decimal`, `high: Decimal`, `low: Decimal`, `close: Decimal`, `volume: int`

### GET `/market-data/quotes`
- **Query**: `symbols: List[str]`, `use_cache: bool = true`
- **Response**: `Dict[str, QuoteResponse]`

---

## 5. Stocks (`/stocks`)

### GET `/stocks/summary`
- **Query**: `symbols: List[str]`
- **Response**: `List[StockSummaryResponse]`

**StockSummaryResponse**: `symbol: str`, `name: str`, `price: float`, `change: float`, `changePercent: float`, `volume: int`, `marketCap: float | null`

### GET `/stocks/{symbol}/quote`
- **Response** `StockQuoteResponse`:

| 필드명 | 타입 |
|--------|------|
| `symbol` | `str` |
| `name` | `str` |
| `price` | `float` |
| `open` | `float` |
| `high` | `float` |
| `low` | `float` |
| `close` | `float` |
| `previousClose` | `float` |
| `change` | `float` |
| `changePercent` | `float` |
| `volume` | `int` |
| `avgVolume` | `int` |
| `marketCap` | `float \| null` |
| `pe` | `float \| null` |
| `eps` | `float \| null` |
| `dividend` | `float \| null` |
| `dividendYield` | `float \| null` |
| `week52High` | `float` |
| `week52Low` | `float` |
| `timestamp` | `str` |

### GET `/stocks/{symbol}/indicators`
- **Response** `StockIndicatorsResponse`:

| 필드명 | 타입 |
|--------|------|
| `symbol` | `str` |
| `timestamp` | `str` |
| `sma_5` | `float \| null` |
| `sma_20` | `float \| null` |
| `sma_60` | `float \| null` |
| `ema_12` | `float \| null` |
| `ema_26` | `float \| null` |
| `rsi` | `float \| null` |
| `macd` | `float \| null` |
| `macd_signal` | `float \| null` |
| `macd_hist` | `float \| null` |
| `bb_upper` | `float \| null` |
| `bb_middle` | `float \| null` |
| `bb_lower` | `float \| null` |
| `volume_sma` | `float \| null` |
| `atr` | `float \| null` |

### GET `/stocks/search`
- **Query**: `query: str` (min 1), `limit: int = 10` (1~100)
- **Response**: `List[StockSearchResponse]` — `symbol: str`, `name: str`, `market: str`, `type: str`, `score: float`

### GET `/stocks/{symbol}/financials`
- **Query**: `report_type: str | None`, `limit: int = 8` (max 40)
- **Response** `StockFinancial` 주요 필드:

| 필드명 | 타입 |
|--------|------|
| `symbol` | `str` |
| `company_name` | `str \| null` |
| `fiscal_year` | `int` |
| `fiscal_quarter` | `int \| null` |
| `report_date` | `str \| null` |
| `filing_date` | `str \| null` |
| `report_type` | `"QUARTERLY" \| "ANNUAL"` |
| `currency` | `str` |
| `revenue` | `float \| null` |
| `operating_income` | `float \| null` |
| `net_income` | `float \| null` |
| `ebitda` | `float \| null` |
| `gross_profit` | `float \| null` |
| `eps` | `float \| null` |
| `eps_diluted` | `float \| null` |
| `shares_outstanding` | `float \| null` |
| `total_assets` | `float \| null` |
| `total_liabilities` | `float \| null` |
| `total_equity` | `float \| null` |
| `cash_and_equivalents` | `float \| null` |
| `total_debt` | `float \| null` |
| `operating_cash_flow` | `float \| null` |
| `investing_cash_flow` | `float \| null` |
| `financing_cash_flow` | `float \| null` |
| `free_cash_flow` | `float \| null` |
| `capital_expenditure` | `float \| null` |
| `roe` | `float \| null` |
| `roa` | `float \| null` |
| `debt_to_equity_ratio` | `float \| null` |
| `current_ratio` | `float \| null` |
| `quick_ratio` | `float \| null` |
| `operating_margin` | `float \| null` |
| `net_profit_margin` | `float \| null` |
| `revenue_growth_yoy` | `float \| null` |
| `net_income_growth_yoy` | `float \| null` |
| `eps_growth_yoy` | `float \| null` |
| `source` | `str \| null` |
| `is_audited` | `bool \| null` |
| `is_consolidated` | `bool \| null` |
| `is_restated` | `bool \| null` |
| `notes` | `str \| null` |

### GET `/stocks/{symbol}/earnings-summary`
- **Query**: `year: int` (2000~2100), `quarter: int` (1~4)
- **Response** `EarningsSummaryResponse`: `symbol: str`, `company: str|null`, `year: int`, `quarter: int`, `summary: str|null`, `highlights: List[str]|null`, `outlook: str|null`, `source: str|null`, `generated_at: str|null`, `error: str|null`

### GET `/stocks/{symbol}/corporate-actions`
- **Query**: `action_type: str | None`, `limit: int = 50` (max 200)
- **Response** `CorporateActionsListResponse`: `symbol: str`, `total: int`, `actions: List[CorporateAction]`

**CorporateAction**: `id: int`, `symbol: str`, `action_type: str`, `ex_date: str|null`, `record_date: str|null`, `payment_date: str|null`, `split_ratio: float|null`, `dividend_amount: float|null`, `dividend_currency: str|null`, `stock_dividend_ratio: float|null`, `rights_ratio: float|null`, `subscription_price: float|null`, `bonus_ratio: float|null`, `adjustment_factor: float|null`, `is_processed: bool`, `source: str|null`, `notes: str|null`

### GET `/stocks/{symbol}/disclosures`
- **Query**: `limit: int = 50` (1~200)
- **Response** `DisclosureListResponse`: `symbol: str`, `total: int`, `disclosures: List[Disclosure]`

**Disclosure**: `id: int`, `title: str`, `url: str|null`, `source: str|null`, `author: str|null`, `published_at: str|null`

### GET `/stocks/mappings/search`
- **Query**: `q: str` (1~50), `active_only: bool = true`, `limit: int = 20` (1~100)
- **Response** `SymbolMappingListResponse`: `total: int`, `mappings: List[SymbolMappingItem]`

**SymbolMappingItem**: `standard_code: str`, `ticker_name: str`, `isin_code: str|null`, `short_code: str|null`, `exchange: str`, `market_type: str|null`, `dart_corp_code: str|null`, `is_active: bool`

### GET `/stocks/mappings/{standard_code}` → `SymbolMappingItem`

---

## 6. Portfolio (`/portfolio`)

### GET `/portfolio`
- **Query**: `account: str | None`
- **Response** `PortfolioResponse`:

| 필드명 | 타입 |
|--------|------|
| `totalValue` | `float` |
| `totalCost` | `float` |
| `totalPL` | `float` |
| `totalPLPercent` | `float` |
| `dayPL` | `float` |
| `dayPLPercent` | `float` |
| `positions` | `List[PortfolioPosition]` |
| `timestamp` | `float` |

**PortfolioPosition**: `symbol: str`, `symbolName: str`, `quantity: int`, `avgPrice: float`, `currentPrice: float`, `profitLoss: float`, `profitLossPercent: float`, `unrealizedPL: float`, `realizedPL: float`

### GET `/portfolio/trades/markers`
- **Query**: `symbol: str`, `start_date: str?`, `end_date: str?`, `limit: int = 100` (1~1000)
- **Response**: `List[TradeMarker]` — `date: str`, `side: str`, `price: float`, `quantity: int`, `pnl: float|null`

### GET `/portfolio/risk`
- **Query**: `account: str?`, `lookback_days: int = 30` (7~365)
- **Response** `PortfolioRiskMetrics`: `total_value: float`, `daily_var_95: float`, `daily_var_99: float`, `sharpe_ratio: float`, `sortino_ratio: float`, `max_drawdown: float`, `beta: float`, `alpha: float`, `volatility: float`, `correlation_to_market: float`, `concentration_risk: float`, `sector_exposure: Dict[str, float]`

---

## 7. Strategies (`/strategies`)

### POST `/strategies`
- **Request** `StrategyConfigRequest`: `name: str` (1~100), `type: str`, `description: str?`, `symbols: List[str]` (min 1), `parameters: dict` (기본 {}), `riskLimits: dict` (기본 {})
- **Response** `StrategyConfigResponse`: `id: str`, `name: str`, `type: str`, `description: str?`, `status: str`, `symbols: List[str]`, `parameters: dict`, `riskLimits: dict`, `createdAt: str`, `updatedAt: str`

### GET `/strategies` → `List[StrategyConfigResponse]` — Query: `status_filter: str?`
### GET `/strategies/{strategy_id}` → `StrategyConfigResponse`
### PUT `/strategies/{strategy_id}` — Request `StrategyUpdateRequest`: `name: str?`, `type: str?`, `description: str?`, `symbols: List[str]?`, `parameters: dict?`, `riskLimits: dict?`
### DELETE `/strategies/{strategy_id}` → `SuccessResponse`
### POST `/strategies/{strategy_id}/start` → `SuccessResponse`
### POST `/strategies/{strategy_id}/stop` → `SuccessResponse`
### POST `/strategies/{strategy_id}/pause` → `SuccessResponse`

### POST `/strategies/{strategy_id}/backtest`
- **Request** `BacktestRequest`: `strategy_id: str`, `symbols: List[str]`, `start_date: str`, `end_date: str`, `initial_capital: float`, `parameters: Dict[str, Any]`
- **Response** `BacktestResponse`:

| 필드명 | 타입 |
|--------|------|
| `backtest_id` | `str` |
| `strategy_id` | `str` |
| `status` | `str` (pending/running/completed/failed) |
| `progress` | `float` |
| `started_at` | `str` |
| `completed_at` | `str \| null` |
| `result` | `BacktestResult \| null` |

**BacktestResult**: `total_return: float`, `total_return_pct: float`, `sharpe_ratio: float`, `max_drawdown: float`, `max_drawdown_pct: float`, `win_rate: float`, `profit_factor: float`, `total_trades: int`, `winning_trades: int`, `losing_trades: int`, `avg_win: float`, `avg_loss: float`, `largest_win: float`, `largest_loss: float`, `trades: List[BacktestTrade]`, `equity_curve: List[EquityPoint]`

**BacktestTrade**: `entry_date: str`, `exit_date: str`, `symbol: str`, `side: str`, `entry_price: float`, `exit_price: float`, `quantity: int`, `pnl: float`, `pnl_pct: float`, `duration_days: int`

**EquityPoint**: `date: str`, `equity: float`, `drawdown: float`

### POST `/strategies/{strategy_id}/optimize`
- **Request** `OptimizeRequest`: `strategy_id: int`, `parameters: Dict[str, ParameterRange]`, `metric: str` (sharpe_ratio/total_return/win_rate), `start_date: str?`, `end_date: str?`, `initial_capital: float?`
  - **ParameterRange**: `min: float`, `max: float`, `step: float`
- **Response** `OptimizeResponse`: `task_id: str`, `status: str`, `total_combinations: int`, `results: List[OptimizationResult]?`, `best_result: OptimizationResult?`, `message: str?`

**OptimizationResult**: `parameters: Dict[str, float]`, `metrics: OptimizationResultMetrics`, `equity_curve: List[{date, value}]?`

**OptimizationResultMetrics**: `sharpe_ratio: float`, `total_return: float`, `max_drawdown: float`, `win_rate: float`, `profit_factor: float`, `total_trades: int`

### GET `/strategies/{strategy_id}/optimization-status`
- **Query**: `task_id: str`
- **Response** `OptimizationTaskStatus`: `task_id: str`, `status: str`, `progress: float`, `total_combinations: int`, `completed_combinations: int`, `started_at: str`, `completed_at: str?`, `results: List[OptimizationResult]?`, `best_result: OptimizationResult?`, `error: str?`

---

## 8. AI (`/ai`)

### POST `/ai/insights`
- **Request** `MarketInsightRequest`: `symbols: List[str]`, `context: str?`
- **Response** `MarketInsightResponse`: `insights: str`, `symbols: List[str]`, `timestamp: str`

### POST `/ai/recommend`
- **Request** `StockRecommendationRequest`: `symbols: List[str]`, `criteria: str?`
- **Response** `StockRecommendationResponse`: `recommendations: List[dict]`, `timestamp: str`

### GET `/ai/sentiment/{symbol}` → `NewsSentimentResponse`: `symbol: str`, `sentiment: str`, `score: float`, `articles: List[dict]`
### GET `/ai/sentiment-timeseries/{symbol}` — Query: `days: int = 30` (1~365) → `dict`
### POST `/ai/entity-extraction` — Request: `text: str`, `entity_types: List[str]?` → Response: `entities: List[dict]`, `text: str`
### POST `/ai/entity-extraction/batch` — Request: `List[EntityExtractionRequest]` → `dict`
### GET `/ai/briefing` — Query: `date: str`, `format: str = "markdown"` → `DailyBriefingResponse`: `date: str`, `content: str`, `format: str`, `timestamp: str`

---

## 9. Search (`/search`)

### GET `/search/news`
- **Query**: `q: str` (1~500), `symbols: str?`, `sentiment: str?`, `date_from: str?`, `date_to: str?`, `source: str?`, `page: int = 1` (1~100), `size: int = 20` (1~100)
- **Response** `NewsSearchResponse`: `articles: List[NewsArticleResponse]`, `total: int`, `page: int`, `page_size: int`

**NewsArticleResponse**: `id: int`, `title: str`, `content: str|null`, `summary: str|null`, `url: str`, `source: str`, `published_at: str`, `symbols: List[str]`, `sentiment: str|null`, `sentiment_score: float|null`

### GET `/search/news/sentiment-trend` ★NEW v3.18
- **Query**: `symbols: str?`, `hours: int = 72` (1~720), `interval: str = "6h"`
- **Response** `SentimentTrendResponse`: `symbol: str|null`, `interval: str`, `data_points: List[SentimentDataPoint]`, `took_ms: int`

**SentimentDataPoint**: `timestamp: str`, `positive: int`, `negative: int`, `neutral: int`, `avg_score: float`

### GET `/search/news/sentiment-spikes` ★NEW v3.18
- **Query**: `hours: int = 24`, `threshold: float = 2.0`, `size: int = 10`
- **Response** `SentimentSpikesResponse`: `spikes: List[SentimentSpike]`, `took_ms: int`

**SentimentSpike**: `symbol: str`, `current_avg: float`, `baseline_avg: float`, `deviation: float`, `article_count: int`, `direction: str`

### GET `/search/journal` ★NEW v3.18
- **Query**: `q: str`, `days: int = 30`, `size: int = 20`
- **Response** `JournalSearchResponse`: `total: int`, `entries: List[JournalEntry]`, `took_ms: int`

**JournalEntry**: `id: str`, `timestamp: str`, `symbol: str`, `action: str`, `trigger_condition: str`, `notes: str`, `pnl: float|null`, `highlight: str|null`

### GET `/search/global` ★NEW v3.18
- **Query**: `q: str` (1~200), `size: int = 10`
- **Response** `GlobalSearchResponse`: `total: int`, `results: List[SearchHit]`, `took_ms: int`

**SearchHit**: `source: str` (news/journal/backtest), `id: str`, `title: str`, `snippet: str`, `timestamp: str`, `score: float`

### GET `/search/backtests` ★NEW v3.18
- **Query**: `q: str?`, `strategy: str?`, `min_return: float?`, `days: int = 90`, `size: int = 20`
- **Response** `BacktestSearchResponse`: `total: int`, `results: List[BacktestHit]`, `took_ms: int`

**BacktestHit**: `id: str`, `strategy_name: str`, `symbol: str`, `total_return: float`, `sharpe_ratio: float`, `max_drawdown: float`, `trade_count: int`, `start_date: str`, `end_date: str`

### GET `/search/market/stats` ★NEW v3.18
- **Query**: `symbols: str` (comma-separated), `days: int = 30`
- **Response** `MarketStatsResponse`: `symbols: List[str]`, `days: int`, `stats: List[SymbolStats]`, `took_ms: int`

**SymbolStats**: `symbol: str`, `avg_close: float`, `max_high: float`, `min_low: float`, `total_volume: int`, `data_points: int`, `volatility: float`

---

## 9-A. Log Search (`/search/logs`) ★NEW v3.18

### GET `/search/logs`
- **Query**: `q: str = ""`, `service: str?` (backend/crawler/tradingbot/frontend), `level: str?` (ERROR/WARNING/INFO/DEBUG), `hours: int = 1` (1~168), `size: int = 50` (1~500), `offset: int = 0`, `trace_id: str?`
- **Response** `LogSearchResponse`: `total: int`, `logs: List[LogEntry]`, `took_ms: int`

**LogEntry**: `timestamp: str`, `service: str`, `level: str`, `logger_name: str|null`, `message: str`, `trace_id: str|null`, `http_method: str|null`, `http_path: str|null`, `http_status: int|null`, `duration_ms: float|null`, `error_type: str|null`, `error_traceback: str|null`

### GET `/search/logs/stats`
- **Query**: `hours: int = 1` (1~168)
- **Response** `LogStatsResponse`: `total_logs: int`, `levels: List[LogLevelStats]`, `services: List[{service: str, count: int}]`, `error_rate_percent: float`, `took_ms: int`

**LogLevelStats**: `level: str`, `count: int`

### GET `/search/logs/errors`
- **Query**: `hours: int = 6` (1~48), `size: int = 20` (1~100)
- **Response** `ErrorSummaryResponse`: `total_errors: int`, `errors: List[ErrorSummaryItem]`, `took_ms: int`

**ErrorSummaryItem**: `message: str`, `count: int`, `service: str`, `last_seen: str`

---

## 9-B. Alerts — ML Anomaly Detection (`/alerts`) ★NEW v3.18

### GET `/alerts/anomalies`
- **Query**: `hours: int = 24`, `min_score: float = 50.0`, `job_id: str?`, `size: int = 50`
- **Response** `AnomaliesResponse`: `anomalies: List[AnomalyRecord]`, `took_ms: int`

**AnomalyRecord**: `timestamp: str`, `job_id: str`, `record_score: float`, `bucket_span: int`, `result_type: str`, `function_description: str|null`, `field_name: str|null`, `partition_field_value: str|null`, `typical: List[float]|null`, `actual: List[float]|null`, `is_interim: bool`

### GET `/alerts/anomalies/stats`
- **Query**: `hours: int = 24`
- **Response** `AnomalyStatsResponse`: `total_anomalies_24h: int`, `critical_count: int`, `warning_count: int`, `info_count: int`, `top_services: List[{service: str, count: int}]`, `took_ms: int`

### POST `/alerts/acknowledge`
- **Request**: `anomaly_id: str`, `acknowledged_by: str?`
- **Response** `AcknowledgeResponse`: `success: bool`, `message: str`

---

## 10. Notes (`/notes`)

### GET `/notes/summary` → `NoteSummaryResponse`: `total: int`, `by_type: Dict[str, int]`, `pinned: int`, `archived: int`

### GET `/notes`
- **Query**: `page: int = 1`, `page_size: int = 20` (1~100), `note_type: str?`, `symbol: str?`, `search: str?`, `pinned_only: bool = false`, `include_archived: bool = false`
- **Response** `NoteListResponse`: `items: List[NoteResponse]`, `total: int`, `page: int`, `page_size: int`

**NoteResponse**: `note_id: int`, `user_id: int`, `symbol: str|null`, `order_id: str|null`, `trade_id: str|null`, `note_type: str`, `title: str`, `content: str`, `tags: List[str]`, `is_pinned: bool`, `is_archived: bool`, `created_at: str|null`, `updated_at: str|null`

### POST `/notes` — Request `CreateNoteRequest`: `title: str`, `content: str`, `note_type: str = "general"`, `symbol: str?`, `order_id: str?`, `trade_id: str?`, `tags: List[str] = []`
### PUT `/notes/{note_id}` — Request `UpdateNoteRequest`: `title: str?`, `content: str?`, `tags: List[str]?`, `is_pinned: bool?`, `is_archived: bool?`
### DELETE `/notes/{note_id}` → 204
### POST `/notes/{note_id}/pin` → `NoteResponse`

---

## 11. Watchlist (`/watchlist`)

### GET `/watchlist` → `WatchlistResponse`: `symbols: List[str]`, `count: int`
### POST `/watchlist` — Request `AddSymbolRequest`: `symbol: str` → `SuccessResponse`
### DELETE `/watchlist/{symbol}` → `SuccessResponse`
### GET `/watchlist/lists` → `List[WatchlistListResponse]`

**WatchlistListResponse**: `list_id: str`, `name: str`, `description: str|null`, `color: str`, `icon: str|null`, `symbols: List[str]`, `count: int`

### POST `/watchlist/lists` — Request `WatchlistListCreate`: `name: str`, `description: str?`, `color: str?`, `icon: str?`
### DELETE `/watchlist/lists/{list_id}` → `SuccessResponse`
### POST `/watchlist/lists/{list_id}/symbols` — Request: `AddSymbolRequest` → `SuccessResponse`
### DELETE `/watchlist/lists/{list_id}/symbols/{symbol}` → `SuccessResponse`

---

## 12. Price Alerts (`/alerts`)

### GET `/alerts/summary` → `AlertSummaryResponse`: `total: int`, `active: int`, `triggered: int`, `inactive: int`

### GET `/alerts`
- **Query**: `filter_status: str?`, `symbol: str?`
- **Response** `AlertListResponse`: `alerts: List[AlertResponse]`, `total: int`

**AlertResponse**: `id: int`, `symbol: str`, `condition: str` (ABOVE/BELOW/PERCENT_UP/PERCENT_DOWN), `target_price: float`, `note: str|null`, `is_active: bool`, `is_triggered: bool`, `triggered_at: str|null`, `triggered_price: float|null`, `created_at: str`, `updated_at: str|null`

### POST `/alerts` — Request `CreateAlertRequest`: `symbol: str`, `condition: str`, `target_price: float`, `note: str?`
### PUT `/alerts/{alert_id}` — Request `UpdateAlertRequest`: `target_price: float?`, `note: str?`, `is_active: bool?`
### DELETE `/alerts/{alert_id}` → 204
### POST `/alerts/{alert_id}/deactivate` → `AlertResponse`

---

## 13. Reports (`/reports`)

### GET `/reports/pnl` — Query: `start_date: str?`, `end_date: str?`, `account: str?`
- **Response** `List[PnLDataItem]`: `date: str`, `realized_pnl: float`, `unrealized_pnl: float`, `total_pnl: float`, `cumulative_pnl: float`

### GET `/reports/fees` — Query: `start_date: str?`, `end_date: str?`, `account: str?`
- **Response** `List[FeeDataItem]`: `date: str`, `commission: float`, `tax: float`, `total_fees: float`

### GET `/reports/balance-history` — Query: `days: int = 90` (1~365), `account: str?`, `limit: int = 1000` (1~5000)
- **Response** `List[BalanceHistoryPoint]`: `id: int`, `account_id: int`, `timestamp: str`, `cash_balance: float`, `available_cash: float`, `equity: float|null`, `old_balance: float`, `new_balance: float`, `delta: float`, `reason: str`

### GET `/reports/equity-curve` — Query: `days: int = 90` (1~365), `account: str?`
- **Response** `List[EquityCurvePoint]`: `date: str`, `cash_balance: float`, `equity: float`, `new_balance: float`

---

## 14. System (`/system`)

### GET `/system/health` (No auth) → `{"status": "healthy", "timestamp": "..."}`
### GET `/system/version` (No auth) → `{"version": "...", "build_time": "..."}`
### GET `/system/health/detailed` → `HealthCheckResponse`: `status: str`, `timestamp: datetime`, `services: dict`
### GET `/system/metrics/summary` → `dict`
### GET `/system/logs/recent` — Query: `level: str?`, `limit: int = 100` (max 1000), `search: str?` → `dict`
### GET `/system/connections` → `dict`
### GET `/system/alerts` — Query: `level: str?`, `limit: int = 50` (max 200), `acknowledged: bool?` → `dict`
### POST `/system/client-errors` — Request `ClientErrorReport`: `error_type: str`, `message: str`, `stack_trace: str?`, `url: str?`, `user_agent: str?`
### GET `/system/notification-settings` → `dict` (ADMIN)
### POST `/system/telegram-test` — Request `TelegramTestRequest`: `message: str` → `dict` (ADMIN)

---

## 15. Admin (`/admin`)

### GET `/admin/health` → `AdminHealthResponse`: `status: str`, `database: {status, pool_size, active_connections}`, `redis: {status, used_memory, connected_clients}`, `uptime_seconds: float`, `timestamp: str`
### GET `/admin/system/info` → `SystemInfo`: `service_name: str`, `version: str`, `environment: str`, `uptime_seconds: float`, `start_time: str`
### POST `/admin/cache/flush` → `FlushCacheResponse`: `success: bool`, `keys_deleted: int`, `message: str`
### POST `/admin/config/update` — Request `ConfigUpdateRequest`: `key: str`, `value: str|bool|int` → `ConfigUpdateResponse`: `success: bool`, `key: str`, `old_value: Any`, `new_value: Any`, `message: str`

### GET `/admin/dlq/tasks` — Query: `limit: int = 100` (1~500)
- **Response** `DLQTaskListResponse`: `pending: List[DLQTaskItem]`, `abandoned: List[DLQTaskItem]`, `stats: DLQStats`
- **DLQTaskItem**: `task_id: str`, `task_type: str`, `error_message: str`, `error_category: str`, `retry_count: int`, `max_retries: int`, `created_at: str`, `failed_at: str`, `status: str`
- **DLQStats**: `pending_count: int`, `abandoned_count: int`, `scheduled_count: int`, `total: int`

### POST `/admin/dlq/replay` — Request `ManualReplayRequest`: `task_ids: List[str]?`, `replay_all: bool = false` → `ManualReplayResponse`: `success: bool`, `replayed_count: int`, `total_requested: int`, `message: str`
### GET `/admin/users` — Query: `page: int = 1`, `page_size: int = 20` (1~100), `search: str?`, `is_active: bool?` → `AdminUserListResponse`: `users: List[AdminUserResponse]`, `total: int`
### GET `/admin/users/{user_id}` → `AdminUserResponse`
### PUT `/admin/users/{user_id}/role` — Request `UpdateUserRoleRequest`: `scopes: List[str]`

---

## 16. Users (`/users`)

### GET `/users/profile` → `UserProfileResponse`: `id: int`, `username: str`, `email: str|null`, `full_name: str|null`, `scopes: List[str]`, `is_active: bool`, `created_at: str`
### PUT `/users/profile` — Request `UserProfileUpdateRequest`: `email: str?`, `full_name: str?`
### GET `/users/preferences` → `UserPreferencesResponse`: `theme: str`, `language: str`, `timezone: str`, `default_account: str?`, `default_symbol: str?`, `notifications_enabled: bool`, `sound_enabled: bool`, `chart_type: str`, `chart_timeframe: str`, `sidebar_collapsed: bool`, `order_confirmation: bool`, `auto_refresh: bool`, `refresh_interval: int`
### PUT `/users/preferences` — Request `UserPreferencesUpdateRequest` (모든 필드 Optional)

---

## 17. Bot (`/bot`)

### GET `/bot/mode` → `TradingModeResponse`: `mode: str`, `description: str`
### PUT `/bot/mode` — Request `TradingModeRequest`: `mode: str` (paper/live)
### POST `/bot/start` → `SuccessResponse`
### POST `/bot/stop` → `SuccessResponse`
### GET `/bot/status` → `BotStatusResponse`: `is_running: bool`, `mode: str`, `uptime: float|null`, `last_action: str|null`, `active_strategies: int`
### GET `/bot/control/status` → `dict`
### GET `/bot/positions` → `dict`
### GET `/bot/journal` → `dict`
### GET `/bot/risk/status` → `dict`
### GET `/bot/sentiment` → `dict`
### POST `/bot/position-sizing/calculate` — Request `PositionSizingRequest`: `symbol: str`, `entry_price: float`, `stop_loss: float`, `risk_percent: float`, `account_balance: float?` → `dict`
### GET `/bot/execution/algorithms` → `dict`
### POST `/bot/execution/simulate` → `dict`

---

## 18. Dashboard (`/dashboard`)

### GET `/dashboard/summary`
- **Query**: `account_number: str`, `orders_limit: int = 10` (1~50), `filled_limit: int = 200` (1~500)
- **Response** `DashboardSummaryResponse`: `balance: Any|null`, `positions: List[Any]`, `recent_orders: List[Any]`, `filled_orders: List[Any]`, `strategies: List[Any]`, `bot_status: Any|null`, `win_rate: {rate, wins, losses, total, total_profit}|null`, `errors: Dict[str, str]`

---

## 19. Calculator (`/trading/calculator`)

### POST `/trading/calculator/fees`
- **Request** `FeeCalculationRequest`: `symbol: str`, `quantity: int`, `price: float`, `side: "BUY"|"SELL"`
- **Response** `FeeCalculationResponse`: `commission: float`, `transaction_tax: float`, `agricultural_tax: float`, `exchange_fee: float`, `total_fees: float`, `total_cost: float`, `net_amount: float`, `effective_fee_rate: float?`, `order_side: str?`, `market_code: str?`, `instrument_type: str?`

### POST `/trading/calculator/profit-loss`
- **Request** `ProfitLossCalculationRequest`: `buy_price: float`, `buy_quantity: int`, `sell_price: float`, `sell_quantity: int`, `market_code: str?`, `instrument_type: str?`
- **Response** `ProfitLossCalculationResponse`: `buy_amount: float`, `sell_amount: float`, `gross_profit: float`, `gross_profit_percent: float`, `buy_fees: float`, `sell_fees: float`, `total_fees: float`, `net_profit: float`, `net_profit_percent: float`, `income_tax_applicable: bool`, `potential_income_tax: float`

### GET `/trading/calculator/fee-schedule` → `dict`

---

## 20. Circuit Breaker (`/circuit-breaker`)

### GET `/circuit-breaker/status` → `CircuitBreakerListResponse`: `breakers: List[CircuitBreakerStatus]`
- **CircuitBreakerStatus**: `name: str`, `state: str` (OPEN/CLOSED/HALF_OPEN), `failure_count: int`, `success_count: int`, `last_failure_time: float|null`, `is_open: bool`, `is_closed: bool`

### GET `/circuit-breaker/status/{breaker_name}` → `CircuitBreakerStatus`
### POST `/circuit-breaker/reset/{breaker_name}` → `CircuitBreakerResetResponse`: `name: str`, `previous_state: str`, `current_state: str`, `message: str`
### POST `/circuit-breaker/reset-all` → `AllCircuitBreakersResetResponse`
### GET `/circuit-breaker/health-check` → `dict`
### POST `/circuit-breaker/{service_name}/force-open` → `CircuitBreakerResetResponse`
### GET `/circuit-breaker/events` — Query: `limit: int = 50`, `breaker_name: str?` → `dict`
### GET `/circuit-breaker/trading-lock` → `TradingLockStatusResponse`: `is_locked: bool`, `reason: str|null`, `locked_at: str|null`
### POST `/circuit-breaker/trading-lock` — Request `TradingLockRequest`: `lock: bool`, `reason: str?`

---

## 21. Prediction (`/prediction`)

### GET `/prediction/score/{symbol}` → `EnsembleScoreResponse`: `symbol: str`, `score: float`, `signal: str`, `confidence: float`, `components: Dict[str, float]`, `timestamp: str`
### POST `/prediction/score/batch` — Request `BatchScoreRequest`: `symbols: List[str]` → `List[EnsembleScoreResponse]`
### GET `/prediction/forecast/{symbol}` — Query: `days: int = 5` (1~30) → `ForecastResponse`: `symbol: str`, `current_price: float`, `forecasts: List[{date, predicted_price, confidence_low, confidence_high}]`, `model_accuracy: float`, `timestamp: str`
### GET `/prediction/anomalies/{symbol}` → `List[AnomalyAlertResponse]`: `symbol: str`, `anomaly_type: str`, `severity: str`, `description: str`, `detected_at: str`, `metric_value: float`, `threshold: float`

---

## 22. Export (`/export`)

공통 Query: `format: str = "csv"` (csv/excel/json)
- `GET /export/orders` — 추가: `start_date: str?`, `end_date: str?`, `symbol: str?`, `status: str?`
- `GET /export/trades` — 추가: `start_date: str?`, `end_date: str?`, `symbol: str?`
- `GET /export/positions`
- `GET /export/portfolio`
- `GET /export/pnl` — 추가: `start_date: str?`, `end_date: str?`

**Response**: `StreamingResponse` (파일 다운로드)

---

## 23. LS Securities (`/ls`)

모든 엔드포인트 → `dict` (LS API raw 데이터)

| 엔드포인트 | Path | Query |
|------------|------|-------|
| `GET /ls/market/orderbook/{symbol}` | symbol | — |
| `GET /ls/market/price/{symbol}` | symbol | — |
| `GET /ls/market/memo/{symbol}` | symbol | `nrec: int = 10` |
| `GET /ls/market/pivot/{symbol}` | symbol | — |
| `GET /ls/market/after-hours-volume/{symbol}` | symbol | — |
| `GET /ls/market/time-trade/{symbol}` | symbol | `cts_time: str = ""`, `cnt: int = 20` |
| `GET /ls/market/minute/{symbol}` | symbol | — |
| `GET /ls/market/period/{symbol}` | symbol | `from_date: str = ""`, `to_date: str = ""` |
| `GET /ls/market/trade-chart/{symbol}` | symbol | — |
| `GET /ls/market/daily-tick/{symbol}` | symbol | — |
| `GET /ls/market/managed-stocks` | — | `gubun: str = "0"`, `jongchk: str = "0"` |
| `GET /ls/market/warning-stocks` | — | `gubun: str = "0"`, `jongchk: str = "0"` |
| `GET /ls/market/low-liquidity` | — | `gubun: str = "0"` |
| `GET /ls/market/limit-prices` | — | `gubun: str = "0"`, `jc_num: int = 0` |
| `GET /ls/market/near-limit` | — | `gubun: str = "0"` |
| `GET /ls/market/volume-surge` | — | `gubun: str = "0"` |
| `GET /ls/market/price-band/{symbol}` | symbol | — |
| `GET /ls/market/after-hours-single/{symbol}` | symbol | — |
| `GET /ls/market/after-hours-expected/{symbol}` | symbol | — |
| `GET /ls/market/foreign-inst/{symbol}` | symbol | — |
| `GET /ls/market/expected-volume` | — | `gubun: str = "0"` |
| `GET /ls/market/multi-time` | — | `symbol: str = ""` |
| `GET /ls/market/current/{symbol}` | symbol | — |
| `GET /ls/market/trade-detail/{symbol}` | symbol | — |
| `GET /ls/market/index-stocks/{index_code}` | index_code | — |
| `GET /ls/chart/investor-trade` | — | `market: str = "1"`, `upcode: str = "001"`, `from_date: str = ""`, `to_date: str = ""` |
| `GET /ls/chart/stock/{symbol}` | symbol | `gubun: str = "2"`, `from_date: str = ""`, `to_date: str = ""` |

---

## 24. Market Sub-Routers (`/market-data/...`)

### GET `/market-data/overview` → `MarketOverviewResponse`
- `indices: List[MarketIndexResponse]`, `topGainers: List[StockSummaryResponse]`, `topLosers: List[StockSummaryResponse]`, `mostActive: List[StockSummaryResponse]`, `sentiment: MarketSentimentResponse`, `updatedAt: str`

**MarketIndexResponse**: `name: str`, `code: str`, `value: float`, `change: float`, `changePercent: float`, `timestamp: str`
**MarketSentimentResponse**: `overall: str`, `bullishPercent: float`, `bearishPercent: float`, `neutralPercent: float`, `fearGreedIndex: int?`, `vix: float?`, `updatedAt: str`

### GET `/market-data/indices` → `List[MarketIndexResponse]`
### GET `/market-data/gainers` — `limit: int = 10` (1~100), `period: "1d"|"1w"|"1m" = "1d"` → `List[StockSummaryResponse]`
### GET `/market-data/losers` — 동일 → `List[StockSummaryResponse]`
### GET `/market-data/active` — 동일 → `List[StockSummaryResponse]`
### GET `/market-data/sentiment` → `MarketSentimentResponse`
### GET `/market-data/kis/rankings` → `dict`
### GET `/market-data/kis/investor` → `dict`
### GET `/market-data/kis/market-info` → `dict`
### GET `/market-data/kis/gainers` — `limit: int = 10` (1~50) → `dict`
### GET `/market-data/kis/losers` — (동일) → `dict`
### GET `/market-data/kis/active` — (동일) → `dict`
### GET `/market-data/kis/market-cap` — (동일) → `dict`
### GET `/market-data/heatmap` → `Dict`
### GET `/market-data/institutional-flow` — `symbol: str?`, `days: int = 30` (1~365) → `InstitutionalFlowResult`: `symbol: str|null`, `flows: List[InvestorFlowRecord]`, `net_flow: float`, `period_days: int`, `timestamp: str`, `data_source: str`
- **InvestorFlowRecord**: `date: str`, `foreigners: float`, `institutions: float`, `individuals: float`, `net_buy: float`

### GET `/market-data/correlation-matrix` — `symbols: str`, `period_days: int = 90` (10~365) → `CorrelationMatrixResponse`: `symbols: List[str]`, `matrix: List[List[float]]`, `timestamp: str`
### POST `/market-data/cointegration` — Request `CointegrationRequest`: `symbol1: str`, `symbol2: str`, `period_days: int`
### POST `/market-data/scanner` — Request `ScannerRequest`: `min_change_pct: float?`, `max_change_pct: float?`, `min_volume_surge: float?`, `trend: "up"|"down"|None` → `ScannerResult`: `matches: List[ScannerHit]`, `total: int`, `filters_applied: ScannerRequest`, `timestamp: str`, `note: str?`
- **ScannerHit**: `symbol: str`, `price: float`, `change_5d_pct: float`, `sma_10: float`, `above_sma: bool`, `data_points: int`

### GET `/market-data/sentiment/summary/{symbol}` — `days: int = 7` (1~90) → `SentimentSummaryResponse`: `symbol: str`, `period_days: int`, `total_news: int`, `avg_sentiment: float`, `sentiment_volatility: float`, `positive_count: int`, `negative_count: int`, `neutral_count: int`, `high_impact_count: int`, `sentiment_ratio: float`
### GET `/market-data/sentiment/recent/{symbol}` — `hours: int = 24` (1~168), `limit: int = 20` (1~100) → `RecentSentimentResponse`
### GET `/market-data/sentiment/timeseries/{symbol}` — `days: int = 30` (1~365), `interval: str = "1 day"` → `SentimentTimeseriesResponse`: `symbol: str`, `days: int`, `interval: str`, `buckets: List[SentimentTimeseriesBucket]`, `total_buckets: int`
- **SentimentTimeseriesBucket**: `bucket: str`, `avg_sentiment: float`, `sentiment_volatility: float`, `news_count: int`, `positive_count: int`, `negative_count: int`, `neutral_count: int`

### GET `/market-data/sectors/performance` — `timeframe: str = "1D"` → `SectorPerformanceResponse`
### GET `/market-data/sectors/rotation` → `Dict`
### GET `/market-data/calendar` — `start_date: str?`, `end_date: str?`, `category: str?` → `CalendarEvent[]`: `date: str`, `time: str`, `event: str`, `category: str`, `impact: str`, `previous: str`, `forecast: str`, `country: str`, `source: str`
### GET `/market-data/orderbook/{symbol}` → `Dict`
### GET `/market-data/status` — `market_type: MarketType = KOSPI` → `MarketStatusResponse`: `kospi_status: str`, `kosdaq_status: str`, `konex_status: str`, `is_trading_day: bool`, `market_open_time: str`, `market_close_time: str`, `current_phase: str`
### POST `/market-data/multi-timeframe` — Request `MultiTimeframeRequest`: `symbol: str`, `timeframes: List[str]` → `MultiTimeframeResponse`: `symbol: str`, `data: List[{timeframe, indicators}]`
### GET `/market-data/volatility/{symbol}` — `period_days: int = 30` (5~252) → `VolatilityDetail`: `symbol: str`, `historical_volatility: float`, `annualized_volatility: float`, `period_days: int`, `average_daily_return: float`, `return_std_dev: float`, `min_price: float`, `max_price: float`, `current_price: float`, `price_range_percent: float`, `volatility_interpretation: str`, `timestamp: str`
### POST `/market-data/volatility/compare` — `symbols: List[str]`, `period_days: int = 30` (5~252) → `List[Dict]`
### GET `/market-data/volatility/{symbol}/percentile` — 동일 query → `Dict`
### POST `/market-data/volatility` — Request `VolatilityRequest`: `symbols: List[str]`, `period_days: int = 30` → `List[VolatilityResponseItem]`
### GET `/market-data/yield-curve` — `country: str = "KOR"`, `instrument_type: str = "TREASURY"` → `YieldCurveResponse`: `country: str`, `instrumentType: str`, `timestamp: str`, `curve: List[YieldCurvePoint]`, `spread_10y_2y: float?`, `isInverted: bool`
- **YieldCurvePoint**: `maturity: str`, `yieldRate: float`, `changeFromPrevDay: float?`

### GET `/market-data/yield-curve/historical-spread` — `country: str = "KOR"`, `instrument_type: str = "TREASURY"`, `days: int = 30` (1~365) → `List[Dict]`

---

## Enum 참조

| Enum | 값 |
|------|------|
| `OrderType` | `MARKET`, `LIMIT`, `STOP`, `STOP_LIMIT` |
| `OrderSide` | `BUY`, `SELL` |
| `OrderStatus` | `PENDING`, `SUBMITTED`, `PARTIALLY_FILLED`, `FILLED`, `CANCELLED`, `REJECTED`, `EXPIRED` |
| `MarketType` | `KOSPI`, `KOSDAQ`, `KONEX` |
| `AlertCondition` | `ABOVE`, `BELOW`, `PERCENT_UP`, `PERCENT_DOWN` |
| `CorporateActionType` | `SPLIT`, `REVERSE_SPLIT`, `DIVIDEND`, `STOCK_DIVIDEND`, `RIGHTS_ISSUE`, `BONUS_ISSUE` |

---

## 공통 응답

**ErrorResponse**: `error_code: str`, `message: str`, `details: dict|null`, `timestamp: datetime`

**SuccessResponse**: `success: bool` (항상 true), `message: str`, `data: dict|null`

---
---

# KIS API 필드 명세

> KIS OpenAPI 엔드포인트의 **정확한 Request 파라미터와 Response 필드명**을 기재합니다.
> Base URL: `http://localhost:28001/api/v1/kis`
> **Response 형식**: 모든 KIS API 응답 값은 `string` 타입 (KIS OpenAPI 특성)

---

## 1. 국내주식 — 시세/호가 (`kis.py`)

### GET `/kis/quote/{symbol}`
- **Path**: `symbol: str` (종목코드, 예: "005930")
- **KIS 함수**: `dsf.inquire_price()`
- **Response 필드명** (output):

| 필드명 | 설명 |
|--------|------|
| `stck_prpr` | 주식 현재가 |
| `stck_oprc` | 시가 |
| `stck_hgpr` | 최고가 |
| `stck_lwpr` | 최저가 |
| `acml_vol` | 누적 거래량 |
| `acml_tr_pbmn` | 누적 거래대금 |
| `prdy_vrss` | 전일 대비 |
| `prdy_ctrt` | 전일 대비율 |
| `per` | PER |
| `pbr` | PBR |
| `eps` | EPS |
| `bps` | BPS |
| `hts_avls` | HTS 시가총액 |
| `stck_mxpr` | 상한가 |
| `stck_llam` | 하한가 |
| `stck_sdpr` | 기준가 |
| `wghn_avrg_stck_prc` | 가중 평균 주가 |
| `hts_frgn_ehrt` | HTS 외국인 소진율 |
| `frgn_ntby_qty` | 외국인 순매수 수량 |
| `pgtr_ntby_qty` | 프로그램 순매수 수량 |
| `pvt_scnd_dmrs_prc` | 피봇 2차 디맨드가 |
| `pvt_frst_dmrs_prc` | 피봇 1차 디맨드가 |
| `pvt_pont_val` | 피봇 포인트 값 |
| `pvt_frst_rlst_prc` | 피봇 1차 저항가 |
| `pvt_scnd_rlst_prc` | 피봇 2차 저항가 |
| `dmrs_val` | 디마크 저점 |
| `rlst_val` | 디마크 고점 |
| `stck_dryy_hgpr` | 연중 최고가 |
| `stck_dryy_lwpr` | 연중 최저가 |
| `w52_hgpr` | 52주 최고가 |
| `w52_lwpr` | 52주 최저가 |
| `whol_loan_rmnd_rate` | 전체 융자 잔고 비율 |
| `ssts_yn` | 공매도 가능 여부 |
| `stck_shrn_iscd` | 주식 단축 종목코드 |
| `fcam_mod_cls_code` | 액면가 변경 구분코드 |
| `lstn_stcn` | 상장 주수 |
| `cpfn_cnnm` | 법인명 |
| `stck_fcam` | 주식 액면가 |
| `bstp_kor_isnm` | 업종 한글명 |

### GET `/kis/asking-price/{symbol}`
- **KIS 함수**: `dsf.inquire_asking_price_exp_ccn()`
- **Response 필드명** (output1 — 호가 데이터):

| 필드명 | 설명 |
|--------|------|
| `askp1` ~ `askp10` | 매도호가 1~10 |
| `bidp1` ~ `bidp10` | 매수호가 1~10 |
| `askp_rsqn1` ~ `askp_rsqn10` | 매도호가 잔량 1~10 |
| `bidp_rsqn1` ~ `bidp_rsqn10` | 매수호가 잔량 1~10 |
| `total_askp_rsqn` | 총 매도호가 잔량 |
| `total_bidp_rsqn` | 총 매수호가 잔량 |
| `antc_mkop_cls_code` | 예상 시장가구분코드 |

- **Response** (output2 — 체결 데이터):

| 필드명 | 설명 |
|--------|------|
| `stck_prpr` | 현재가 |
| `pstm_oprc` | 장시작후 시가 |
| `pstm_clpr` | 장시작후 종가 |
| `pstm_hgpr` | 장시작후 최고가 |
| `pstm_lwpr` | 장시작후 최저가 |
| `pstm_vol` | 장시작후 거래량 |
| `pstm_tr_pbmn` | 장시작후 거래대금 |

### GET `/kis/conclusion/{symbol}`
- **KIS 함수**: `dsf.inquire_ccnl()`
- **Response 필드명**: `stck_prpr`, `stck_cntg_hour`, `tday_rltv`, `prdy_vrss`, `prdy_vrss_sign`, `prdy_ctrt`, `acml_vol`, `cnqn`

### GET `/kis/daily-price/{symbol}`
- **Query**: `period: str = "D"` (D/W/M), `start_date: str = ""`, `end_date: str = ""`
- **KIS 함수**: `dsf.inquire_daily_itemchartprice()`
- **Response 필드명**:

| 필드명 | 설명 |
|--------|------|
| `stck_bsop_date` | 주식 영업일자 (YYYYMMDD) |
| `stck_oprc` | 시가 |
| `stck_hgpr` | 최고가 |
| `stck_lwpr` | 최저가 |
| `stck_clpr` | 종가 |
| `acml_vol` | 누적 거래량 |
| `acml_tr_pbmn` | 누적 거래대금 |
| `prdy_vrss` | 전일 대비 |
| `prdy_vrss_sign` | 전일 대비 부호 |
| `prdy_ctrt` | 전일 대비율 |
| `flng_cls_code` | 락 구분코드 |
| `mod_yn` | 분할/병합 여부 |

### GET `/kis/time-chart/{symbol}`
- **KIS 함수**: `dsf.inquire_time_itemchartprice()`
- **Response 필드명**: `stck_cntg_hour` (체결시간), `stck_prpr`, `stck_oprc`, `stck_hgpr`, `stck_lwpr`, `cntg_vol` (체결 거래량), `acml_vol`, `acml_tr_pbmn`

### GET `/kis/vi-status/{symbol}`
- **KIS 함수**: `dsf.inquire_vi_status()`
- **Response 필드명**: VI 발동 관련 정보

### GET `/kis/overtime/{symbol}`
- **KIS 함수**: `dsf.inquire_daily_overtime_price()`
- **Response 필드명**: 시간외 단일가 시세

---

## 2. 국내주식 — 랭킹 (`kis.py`)

### GET `/kis/ranking/fluctuation`
- **KIS 함수**: `dsf.fluctuation()`
- **Response 필드명**:

| 필드명 | 설명 |
|--------|------|
| `hts_kor_isnm` | HTS 한글 종목명 |
| `mksc_shrn_iscd` | 유가증권 단축 종목코드 |
| `stck_prpr` | 현재가 |
| `prdy_vrss` | 전일 대비 |
| `prdy_ctrt` | 전일 대비율 |
| `acml_vol` | 누적 거래량 |
| `acml_tr_pbmn` | 누적 거래대금 |
| `data_rank` | 순위 |
| `stck_oprc` | 시가 |
| `stck_hgpr` | 최고가 |
| `stck_lwpr` | 최저가 |

### GET `/kis/ranking/volume`
- **KIS 함수**: `dsf.volume_rank()`
- **Response 필드명**: `hts_kor_isnm`, `mksc_shrn_iscd`, `stck_prpr`, `prdy_vrss`, `prdy_ctrt`, `acml_vol`, `acml_tr_pbmn`, `data_rank`

### GET `/kis/ranking/market-cap`
- **KIS 함수**: `dsf.market_cap()`
- **Response 필드명**: `hts_kor_isnm`, `mksc_shrn_iscd`, `stck_prpr`, `prdy_vrss`, `prdy_ctrt`, `stck_avls` (시가총액)

### GET `/kis/ranking/disparity` — `dsf.disparity()`
### GET `/kis/ranking/near-new-highlow` — `dsf.near_new_highlow()`

---

## 3. 국내주식 — 투자자 (`kis.py`)

### GET `/kis/investor/{symbol}`
- **KIS 함수**: `dsf.inquire_investor()`
- **Response 필드명**:

| 필드명 | 설명 |
|--------|------|
| `ivst_cate_nm` | 투자자 카테고리명 (개인/외국인/기관 등) |
| `cntg_qty` | 체결 수량 |
| `cntg_amt` | 체결 금액 |
| `cntg_rate` | 체결 비율 |
| `prdy_cntg_qty` | 전일 체결 수량 |
| `prdy_cntg_amt` | 전일 체결 금액 |

### GET `/kis/investor/foreign-institution` — `dsf.foreign_institution_total()`
### GET `/kis/member/{symbol}` — `dsf.inquire_member()`

---

## 4. 국내주식 — 뉴스/투자의견/재무 (`kis.py`)

### GET `/kis/news/{symbol}` — `dsf.news_title()`
- **Response**: `data_dt` (일자), `hts_pbnt_titl_cn` (제목), `stck_shrn_iscd` (종목코드)

### GET `/kis/opinion/{symbol}` — `dsf.invest_opinion()`

### GET `/kis/financial/{symbol}/balance-sheet`
- **KIS 함수**: `dsf.finance_balance_sheet()`
- **Response**: `bsop_date`, `acount_nm`, `acount_val`, `asst` (자산), `lbl` (부채), `scap` (자본)

### GET `/kis/financial/{symbol}/income-statement`
- **KIS 함수**: `dsf.finance_income_statement()`
- **Response**: `bsop_date`, `acount_nm`, `acount_val`, `sale` (매출), `oprt_prfi` (영업이익), `thtr_ntin` (당기순이익)

### GET `/kis/financial/{symbol}/ratios`
- **KIS 함수**: `dsf.finance_growth_ratio()` + `dsf.finance_profit_ratio()` + `dsf.finance_stability_ratio()`
- **Response**: `{ growth: [...], profit: [...], stability: [...] }`

### GET `/kis/financial/{symbol}/estimate` — `dsf.estimate_perform()`

---

## 5. 국내주식 — 기업정보/신용 (`kis.py`)

### GET `/kis/corporate/{symbol}/dividend` — 배당 데이터
### GET `/kis/corporate/{symbol}/all` — 전체 기업행동 데이터
### GET `/kis/credit/{symbol}` — `dsf.credit_balance()` — 신용잔고
### GET `/kis/short-sale/{symbol}` — `dsf.daily_short_sale()` — 공매도

---

## 6. 국내주식 — 계좌 (인증 필요) (`kis.py`)

### GET `/kis/account/balance`
- **KIS 함수**: `dsf.inquire_balance()`
- **Response** (output1 — 보유종목):

| 필드명 | 설명 |
|--------|------|
| `pdno` | 상품번호 (종목코드) |
| `prdt_name` | 상품명 |
| `hldg_qty` | 보유수량 |
| `pchs_avg_pric` | 매입평균가격 |
| `prpr` | 현재가 |
| `evlu_pfls_amt` | 평가손익금액 |
| `evlu_pfls_rt` | 평가손익률 |
| `evlu_amt` | 평가금액 |

- **Response** (output2 — 계좌 요약):

| 필드명 | 설명 |
|--------|------|
| `dnca_tot_amt` | 예수금 총액 |
| `scts_evlu_amt` | 유가증권 평가금액 |
| `tot_evlu_amt` | 총 평가금액 |
| `nass_amt` | 순자산금액 |
| `pchs_amt_smtl_amt` | 매입금액 합계 |
| `evlu_pfls_smtl_amt` | 평가손익 합계 |

### GET `/kis/account/orderable/{symbol}`
- **Query**: `price: int = 0`
- **KIS 함수**: `dsf.inquire_psbl_order()`
- **Response**: `ord_psbl_cash` (주문가능현금), `ord_psbl_sbst` (주문가능대용), `max_buy_qty` (최대매수수량)

### GET `/kis/account/sellable/{symbol}` — `dsf.inquire_psbl_sell()`
### GET `/kis/account/period-profit` — `dsf.inquire_period_profit()`

---

## 7. 국내주식 — 지수 (`kis.py`)

### GET `/kis/index/{index_code}`
- **Path**: `index_code: str` (기본 "0001" = KOSPI)
- **KIS 함수**: `dsf.inquire_index_price()`
- **Response**: `basDt`, `idxIndCd`, `idxIndNm`, `clpr` (현재가), `oprc`, `hgpr`, `lwpr`, `updn` (전일대비), `updn_rate`, `tr_vol`, `tr_amount`

### GET `/kis/index/{index_code}/daily` — `dsf.inquire_index_daily_price()`

---

## 8. 해외주식 기본 (`kis.py`)

### GET `/kis/overseas/quote/{exchange}/{symbol}` — 해외주식 현재가
### GET `/kis/overseas/daily/{exchange}/{symbol}` — 해외주식 일별 시세
### GET `/kis/overseas/balance` — 해외주식 잔고

---

## 9. 채권/선물/ELW/ETF 기본 (`kis.py`)

- `GET /kis/bond/{bond_code}` — 채권 현재가
- `GET /kis/bond/{bond_code}/daily` — 채권 일별 시세
- `GET /kis/bond/search` — 채권 검색
- `GET /kis/futures/{symbol}` — 선물 현재가
- `GET /kis/futures/{symbol}/daily` — 선물 일별
- `GET /kis/elw/{symbol}` — ELW 현재가
- `GET /kis/elw/{symbol}/greeks` — ELW 그릭스
- `GET /kis/etf/{symbol}` — ETF 현재가
- `GET /kis/etf/{symbol}/nav` — ETF NAV
- `GET /kis/etf/{symbol}/components` — ETF 구성종목

---

## 10. WebSocket Types (`kis.py`)

### GET `/kis/ws-types`
- **Query**: `category: str | None`
- **Response**: `total: int`, `categories: List[str]`, `types: List[KisWsType]`
- **KisWsType**: `category: str`, `name: str`, `description: str`, `tr_id: str`

---

## 11-16. 국내주식 확장 (`kis_domestic_extra.py`)

시세 확장, 시간외, 랭킹 확장, 예상, 투자자/프로그램매매 등 상세는 API_FUNCTION_LIST.md의 KIS 섹션 참조.

---

## 17-21. 채권/선물/해외/ELW/ETF 확장

상세 엔드포인트 및 필드는 API_FUNCTION_LIST.md의 해당 섹션 참조.

---

## KIS API 공통 참조

### Exchange Code (해외)
| 코드 | 거래소 |
|------|--------|
| `NASD` | 나스닥 |
| `NYSE` | 뉴욕 |
| `AMEX` | 아멕스 |
| `SEHK` | 홍콩 |
| `SHAA` | 상해A |
| `SZAA` | 심천A |
| `TKSE` | 도쿄 |
| `HASE` | 하노이 |
| `VNSE` | 호치민 |

### Market Division Code (국내)
| 코드 | 시장 |
|------|------|
| `J` | 주식/ETF/ETN |
| `W` | ELW |
| `U` | 업종/지수 |
| `F` | 선물 |
| `O` | 옵션 |
| `B` | 채권 |
| `E` | ETF(NAV) |

### 매도매수 구분코드
| 코드 | 설명 |
|------|------|
| `01` | 매도 |
| `02` | 매수 |
| `00` | 전체 |

### 기간구분코드
| 코드 | 설명 |
|------|------|
| `D` | 일 |
| `W` | 주 |
| `M` | 월 |
| `Y` | 년 |

### 전일대비 부호
| 코드 | 설명 |
|------|------|
| `1` | 상한 |
| `2` | 상승 |
| `3` | 보합 |
| `4` | 하한 |
| `5` | 하락 |

