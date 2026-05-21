# Frontend API Reference — TypeScript 인터페이스 완전 필드 명세

**Version**: 3.18.0 | **Updated**: 2026-05-20

> Frontend에서 사용하는 **모든 TypeScript 인터페이스/타입의 정확한 필드명과 타입**을 기재합니다.
> API 클라이언트: `@/lib/api/client.ts`, KIS 클라이언트: `@/lib/api/kis.ts`, LS 클라이언트: `@/lib/api/ls.ts`
> 훅: `@/lib/hooks/use-queries.ts`, `@/lib/hooks/use-kis-queries.ts`, `@/lib/hooks/use-ls-queries.ts`
> 컴포넌트별 사용 매핑은 [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md) 참조.

---

## 1. Enum & Type Alias

```typescript
enum OrderType { MARKET = 'MARKET', LIMIT = 'LIMIT', STOP = 'STOP', STOP_LIMIT = 'STOP_LIMIT' }
enum OrderSide { BUY = 'BUY', SELL = 'SELL' }
type CorporateActionType = 'SPLIT' | 'REVERSE_SPLIT' | 'DIVIDEND' | 'STOCK_DIVIDEND' | 'RIGHTS_ISSUE' | 'BONUS_ISSUE'
type AlertCondition = 'ABOVE' | 'BELOW' | 'PERCENT_UP' | 'PERCENT_DOWN'
type WsMessageType = 'subscribe' | 'unsubscribe' | 'price_update' | 'order_update' | 'position_update' | 'trade_execution' | 'bot_log'
```

---

## 2. Auth 관련

### `LoginRequest`
| 필드명 | 타입 | 필수 |
|--------|------|------|
| `username` | `string` | ✅ |
| `password` | `string` | ✅ |

### `TokenResponse`
| 필드명 | 타입 |
|--------|------|
| `access_token` | `string` |
| `refresh_token` | `string` |
| `token_type` | `string` |
| `expires_in` | `number` |

### `UserResponse`
| 필드명 | 타입 |
|--------|------|
| `id` | `string` |
| `username` | `string` |
| `email` | `string?` |
| `full_name` | `string?` |
| `scopes` | `string[]` |
| `created_at` | `string` |

### `RefreshTokenRequest`
| 필드명 | 타입 |
|--------|------|
| `refresh_token` | `string` |

---

## 3. Order 관련

### `OrderCreateRequest`
| 필드명 | 타입 | 필수 |
|--------|------|------|
| `symbol` | `string` | ✅ |
| `side` | `OrderSide` | ✅ |
| `quantity` | `number` | ✅ |
| `price` | `number \| null` | ❌ |
| `order_type` | `OrderType` | ✅ |
| `strategy_id` | `string \| null` | ❌ |
| `stop_price` | `number \| null` | ❌ |
| `stop_loss` | `number \| null` | ❌ |
| `take_profit` | `number \| null` | ❌ |

### `OrderResponse`
| 필드명 | 타입 |
|--------|------|
| `id` | `string` |
| `account_id` | `string` |
| `symbol` | `string` |
| `side` | `string` |
| `order_type` | `string` |
| `quantity` | `number` |
| `filled_quantity` | `number` |
| `price` | `number \| null` |
| `average_fill_price` | `number \| null` |
| `status` | `string` |
| `broker_order_id` | `string \| null` |
| `rejection_reason` | `string \| null` |
| `strategy_id` | `string \| null` |
| `trade_rationale` | `string \| null` |
| `stop_loss` | `number \| null` |
| `take_profit` | `number \| null` |
| `fee` | `number \| null` |
| `stock_name` | `string \| null` |
| `created_at` | `string` |
| `updated_at` | `string \| null` |

### `OrderCancelRequest`
| 필드명 | 타입 |
|--------|------|
| `order_id` | `string` |
| `quantity` | `number \| null` |

### `OrderValidationRequest`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `side` | `OrderSide` |
| `quantity` | `number` |
| `price` | `number?` |
| `order_type` | `OrderType` |

### `OrderValidationResponse`
| 필드명 | 타입 |
|--------|------|
| `is_valid` | `boolean` |
| `errors` | `string[]` |
| `warnings` | `string[]` |
| `estimated_cost` | `number` |
| `estimated_fees` | `number` |
| `available_cash` | `number` |

---

## 4. Market Data 관련

### `CandleResponse`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `timestamp` | `string` |
| `timeframe` | `string` |
| `open` | `number` |
| `high` | `number` |
| `low` | `number` |
| `close` | `number` |
| `volume` | `number` |

### `HistoricalDataRequest`
| 필드명 | 타입 | 필수 |
|--------|------|------|
| `symbol` | `string` | ✅ |
| `start_date` | `string \| null` | ❌ |
| `end_date` | `string \| null` | ❌ |
| `timeframe` | `string` | ✅ |

### `MarketStatusResponse`
| 필드명 | 타입 |
|--------|------|
| `kospi_status` | `string` |
| `kosdaq_status` | `string` |
| `konex_status` | `string` |
| `is_trading_day` | `boolean` |
| `market_open_time` | `string` |
| `market_close_time` | `string` |
| `current_phase` | `string` |

### `MarketOverview`
| 필드명 | 타입 |
|--------|------|
| `indices` | `MarketIndex[]` |
| `topGainers` | `StockSummary[]` |
| `topLosers` | `StockSummary[]` |
| `mostActive` | `StockSummary[]` |
| `sentiment` | `MarketSentiment` |
| `updatedAt` | `string` |

### `MarketIndex`
| 필드명 | 타입 |
|--------|------|
| `name` | `string` |
| `code` | `string` |
| `value` | `number` |
| `change` | `number` |
| `changePercent` | `number` |
| `timestamp` | `string` |

### `StockSummary`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `name` | `string` |
| `price` | `number` |
| `change` | `number` |
| `changePercent` | `number` |
| `volume` | `number` |
| `marketCap` | `number?` |

### `MarketSentiment`
| 필드명 | 타입 |
|--------|------|
| `overall` | `'bullish' \| 'bearish' \| 'neutral'` |
| `bullishPercent` | `number` |
| `bearishPercent` | `number` |
| `neutralPercent` | `number` |
| `fearGreedIndex` | `number?` |
| `vix` | `number?` |
| `updatedAt` | `string` |

---

## 5. Account 관련

### `AccountBalanceResponse`
| 필드명 | 타입 |
|--------|------|
| `account_number` | `string` |
| `account_name` | `string` |
| `cash_balance` | `number` |
| `available_cash` | `number` |
| `initial_balance` | `number` |
| `is_active` | `boolean` |
| `updated_at` | `string` |
| `total_value` | `number?` |
| `positions_value` | `number?` |
| `total_pnl` | `number?` |
| `total_pnl_pct` | `number?` |
| `reserved_cash` | `number?` |
| `margin_usage_pct` | `number?` |
| `max_drawdown_pct` | `number?` |
| `position_count` | `number?` |

### `AccountSyncRequest`
| 필드명 | 타입 |
|--------|------|
| `account_number` | `string` |
| `force_sync` | `boolean?` |
| `sync_positions` | `boolean?` |

### `AccountSyncResponse`
| 필드명 | 타입 |
|--------|------|
| `success` | `boolean` |
| `account_number` | `string` |
| `timestamp` | `string` |
| `balance_updated` | `boolean` |
| `balance_diff` | `BalanceDifference \| null` |
| `positions_synced` | `number` |
| `positions_updated` | `number` |
| `position_details` | `PositionSyncDetail[]` |
| `warnings` | `string[]` |
| `errors` | `string[]` |

### `BalanceDifference`
`previous_cash: number`, `current_cash: number`, `difference: number`, `difference_pct: number`

### `PositionSyncDetail`
`symbol: string`, `local_quantity: number`, `external_quantity: number`, `synced: boolean`, `updated: boolean`

---

## 6. Position 관련

### `PositionResponse`
| 필드명 | 타입 |
|--------|------|
| `id` | `string` |
| `account_id` | `string` |
| `account_number` | `string?` |
| `symbol` | `string` |
| `name` | `string` |
| `quantity` | `number` |
| `average_price` | `number` |
| `current_price` | `number` |
| `unrealized_pnl` | `number` |
| `unrealized_pnl_pct` | `number` |
| `realized_pnl` | `number` |
| `total_pnl` | `number` |
| `total_pnl_pct` | `number` |
| `market_value` | `number` |
| `cost_basis` | `number` |
| `status` | `'OPEN' \| 'CLOSED'?` |
| `strategy_name` | `string?` |
| `created_at` | `string` |
| `updated_at` | `string` |

---

## 7. Strategy 관련

### `StrategyConfig`
| 필드명 | 타입 |
|--------|------|
| `id` | `string` |
| `name` | `string` |
| `type` | `string` |
| `description` | `string?` |
| `status` | `string` |
| `symbols` | `string[]` |
| `parameters` | `Record<string, any>` |
| `riskLimits` | `Record<string, any>` |
| `createdAt` | `string` |
| `updatedAt` | `string` |

### `StrategyPerformanceResponse`
| 필드명 | 타입 |
|--------|------|
| `strategyId` | `string` |
| `totalTrades` | `number` |
| `winRate` | `number` |
| `profitLoss` | `number` |
| `profitLossPercent` | `number` |
| `sharpeRatio` | `number` |
| `maxDrawdown` | `number` |
| `avgWin` | `number` |
| `avgLoss` | `number` |
| `updatedAt` | `string` |

### `BacktestRequest`
| 필드명 | 타입 |
|--------|------|
| `strategy_id` | `string` |
| `symbols` | `string[]` |
| `start_date` | `string` |
| `end_date` | `string` |
| `initial_capital` | `number` |
| `parameters` | `Record<string, any>` |

### `BacktestResponse`
| 필드명 | 타입 |
|--------|------|
| `backtest_id` | `string` |
| `strategy_id` | `string` |
| `status` | `'pending' \| 'running' \| 'completed' \| 'failed'` |
| `progress` | `number` |
| `started_at` | `string` |
| `completed_at` | `string \| null` |
| `result` | `BacktestResult \| null` |

### `BacktestResult`
| 필드명 | 타입 |
|--------|------|
| `total_return` | `number` |
| `total_return_pct` | `number` |
| `sharpe_ratio` | `number` |
| `max_drawdown` | `number` |
| `max_drawdown_pct` | `number` |
| `win_rate` | `number` |
| `profit_factor` | `number` |
| `total_trades` | `number` |
| `winning_trades` | `number` |
| `losing_trades` | `number` |
| `avg_win` | `number` |
| `avg_loss` | `number` |
| `largest_win` | `number` |
| `largest_loss` | `number` |
| `trades` | `BacktestTrade[]` |
| `equity_curve` | `EquityPoint[]` |

### `BacktestTrade`
`entry_date: string`, `exit_date: string`, `symbol: string`, `side: string`, `entry_price: number`, `exit_price: number`, `quantity: number`, `pnl: number`, `pnl_pct: number`, `duration_days: number`

### `EquityPoint`
`date: string`, `equity: number`, `drawdown: number`

### `OptimizeRequest`
| 필드명 | 타입 |
|--------|------|
| `strategy_id` | `number` |
| `parameters` | `Record<string, ParameterRange>` |
| `metric` | `'sharpe_ratio' \| 'total_return' \| 'win_rate'` |
| `start_date` | `string?` |
| `end_date` | `string?` |
| `initial_capital` | `number?` |

### `ParameterRange`
`min: number`, `max: number`, `step: number`

### `OptimizeResponse`
| 필드명 | 타입 |
|--------|------|
| `task_id` | `string` |
| `status` | `'pending' \| 'running' \| 'completed' \| 'failed'` |
| `total_combinations` | `number` |
| `results` | `OptimizationResult[]?` |
| `best_result` | `OptimizationResult?` |
| `message` | `string?` |

### `OptimizationResult`
`parameters: Record<string, number>`, `metrics: OptimizationResultMetrics`, `equity_curve?: Array<{date: string; value: number}>`

### `OptimizationResultMetrics`
`sharpe_ratio: number`, `total_return: number`, `max_drawdown: number`, `win_rate: number`, `profit_factor: number`, `total_trades: number`

### `OptimizationTaskStatus`
`task_id: string`, `status: string`, `progress: number`, `total_combinations: number`, `completed_combinations: number`, `started_at: string`, `completed_at?: string`, `results?: OptimizationResult[]`, `best_result?: OptimizationResult`, `error?: string`

---

## 8. Stock 관련

### `StockIndicators`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `timestamp` | `string` |
| `sma_5` | `number?` |
| `sma_20` | `number?` |
| `sma_60` | `number?` |
| `ema_12` | `number?` |
| `ema_26` | `number?` |
| `rsi` | `number?` |
| `macd` | `number?` |
| `macd_signal` | `number?` |
| `macd_hist` | `number?` |
| `bb_upper` | `number?` |
| `bb_middle` | `number?` |
| `bb_lower` | `number?` |
| `volume_sma` | `number?` |
| `atr` | `number?` |

### `StockFinancial`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `company_name` | `string?` |
| `fiscal_year` | `number` |
| `fiscal_quarter` | `number?` |
| `report_date` | `string?` |
| `filing_date` | `string?` |
| `report_type` | `'QUARTERLY' \| 'ANNUAL'` |
| `currency` | `string` |
| `revenue` | `number?` |
| `operating_income` | `number?` |
| `net_income` | `number?` |
| `ebitda` | `number?` |
| `gross_profit` | `number?` |
| `eps` | `number?` |
| `eps_diluted` | `number?` |
| `shares_outstanding` | `number?` |
| `total_assets` | `number?` |
| `total_liabilities` | `number?` |
| `total_equity` | `number?` |
| `cash_and_equivalents` | `number?` |
| `total_debt` | `number?` |
| `operating_cash_flow` | `number?` |
| `investing_cash_flow` | `number?` |
| `financing_cash_flow` | `number?` |
| `free_cash_flow` | `number?` |
| `capital_expenditure` | `number?` |
| `roe` | `number?` |
| `roa` | `number?` |
| `debt_to_equity_ratio` | `number?` |
| `current_ratio` | `number?` |
| `quick_ratio` | `number?` |
| `operating_margin` | `number?` |
| `net_profit_margin` | `number?` |
| `revenue_growth_yoy` | `number?` |
| `net_income_growth_yoy` | `number?` |
| `eps_growth_yoy` | `number?` |
| `source` | `string?` |
| `is_audited` | `boolean?` |
| `is_consolidated` | `boolean?` |
| `is_restated` | `boolean?` |
| `notes` | `string?` |

### `SearchResult`
`symbol: string`, `name: string`, `market: string`, `type?: string`, `score: number`

### `SymbolMappingItem`
`standard_code: string`, `ticker_name: string`, `isin_code: string | null`, `short_code: string | null`, `exchange: string`, `market_type: string | null`, `dart_corp_code: string | null`, `is_active: boolean`

### `SymbolMappingListResponse`
`total: number`, `mappings: SymbolMappingItem[]`

---

## 9. Portfolio 관련

### `PortfolioSummary`
| 필드명 | 타입 |
|--------|------|
| `totalValue` | `number` |
| `totalCost` | `number` |
| `totalPL` | `number` |
| `totalPLPercent` | `number` |
| `dayPL` | `number` |
| `dayPLPercent` | `number` |
| `positions` | `PortfolioPosition[]` |
| `timestamp` | `number` |

### `PortfolioPosition`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `symbolName` | `string` |
| `quantity` | `number` |
| `avgPrice` | `number` |
| `currentPrice` | `number` |
| `profitLoss` | `number` |
| `profitLossPercent` | `number` |
| `unrealizedPL` | `number` |
| `realizedPL` | `number` |

---

## 10. Scanner / Analytics 관련

### `ScannerRequest`
| 필드명 | 타입 |
|--------|------|
| `min_change_pct` | `number?` |
| `max_change_pct` | `number?` |
| `min_volume_surge` | `number?` |
| `trend` | `'up' \| 'down'?` |

### `ScannerHit`
`symbol: string`, `price: number`, `change_5d_pct: number`, `sma_10: number`, `above_sma: boolean`, `data_points: number`

### `ScannerResult`
`matches: ScannerHit[]`, `total: number`, `filters_applied: ScannerRequest`, `timestamp: string`, `note?: string`

### `CalendarEvent`
| 필드명 | 타입 |
|--------|------|
| `date` | `string` |
| `time` | `string` |
| `event` | `string` |
| `category` | `'monetary_policy' \| 'economic_indicator'` |
| `impact` | `'critical' \| 'high' \| 'medium'` |
| `previous` | `string` |
| `forecast` | `string` |
| `country` | `string` |
| `source` | `string` |

### `CalendarResult`
`events: CalendarEvent[]`, `period: string`, `count: number`, `timestamp: string`

### `InvestorFlowRecord`
`date: string`, `foreigners: number`, `institutions: number`, `individuals: number`, `net_buy: number`

### `InstitutionalFlowResult`
`symbol: string | null`, `flows: InvestorFlowRecord[]`, `net_flow: number`, `period_days: number`, `timestamp: string`, `data_source: string`

### `HeatmapStockEntry`
`symbol: string`, `price: number | null`, `change_pct: number`

### `SectorHeatmapEntry`
`sector_name: string`, `stocks: HeatmapStockEntry[]`, `avg_change_pct: number`

### `MarketHeatmapResult`
`sectors: SectorHeatmapEntry[]`, `timestamp: string`, `market_status: string`

### `CorrelationMatrixResponse`
`symbols: string[]`, `matrix: number[][]`, `timestamp: string`

### `VolatilityRequest`
`symbols: string[]`, `period_days?: number`

### `VolatilityResponse`
`symbol: string`, `volatility: number`, `annualized_volatility: number`, `period_days: number`, `timestamp: string`

### `VolatilityDetail`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `historical_volatility` | `number` |
| `annualized_volatility` | `number` |
| `period_days` | `number` |
| `average_daily_return` | `number` |
| `return_std_dev` | `number` |
| `min_price` | `number` |
| `max_price` | `number` |
| `current_price` | `number` |
| `price_range_percent` | `number` |
| `volatility_interpretation` | `string` |
| `timestamp` | `string` |

### `YieldCurvePoint`
`maturity: string`, `yieldRate: number`, `changeFromPrevDay?: number`

### `YieldCurveResponse`
`country: string`, `instrumentType: string`, `timestamp: string`, `curve: YieldCurvePoint[]`, `spread_10y_2y?: number`, `isInverted: boolean`

---

## 11. Sentiment 관련

### `SentimentSummaryResponse`
| 필드명 | 타입 |
|--------|------|
| `symbol` | `string` |
| `period_days` | `number` |
| `total_news` | `number` |
| `avg_sentiment` | `number` |
| `sentiment_volatility` | `number` |
| `positive_count` | `number` |
| `negative_count` | `number` |
| `neutral_count` | `number` |
| `high_impact_count` | `number` |
| `sentiment_ratio` | `number` |

### `SentimentTimeseriesBucket`
`bucket: string`, `avg_sentiment: number`, `sentiment_volatility: number`, `news_count: number`, `positive_count: number`, `negative_count: number`, `neutral_count: number`

### `SentimentTimeseriesResponse`
`symbol: string`, `days: number`, `interval: string`, `buckets: SentimentTimeseriesBucket[]`, `total_buckets: number`

---

## 12. Alert 관련

### `PriceAlert`
| 필드명 | 타입 |
|--------|------|
| `id` | `number` |
| `symbol` | `string` |
| `condition` | `AlertCondition` |
| `target_price` | `number` |
| `note` | `string \| null` |
| `is_active` | `boolean` |
| `is_triggered` | `boolean` |
| `triggered_at` | `string \| null` |
| `triggered_price` | `number \| null` |
| `created_at` | `string` |
| `updated_at` | `string \| null` |

### `CreateAlertRequest`
`symbol: string`, `condition: AlertCondition`, `target_price: number`, `note?: string`

### `UpdateAlertRequest`
`target_price?: number`, `note?: string`, `is_active?: boolean`

### `AlertListResponse`
`alerts: PriceAlert[]`, `total: number`

### `AlertSummaryResponse`
`total: number`, `active: number`, `triggered: number`, `inactive: number`

---

## 13. Note 관련

### `NoteItem`
| 필드명 | 타입 |
|--------|------|
| `note_id` | `number` |
| `user_id` | `number` |
| `symbol` | `string \| null` |
| `order_id` | `string \| null` |
| `trade_id` | `string \| null` |
| `note_type` | `string` |
| `title` | `string` |
| `content` | `string` |
| `tags` | `string[]` |
| `is_pinned` | `boolean` |
| `is_archived` | `boolean` |
| `created_at` | `string \| null` |
| `updated_at` | `string \| null` |

### `NoteListResponse`
`items: NoteItem[]`, `total: number`, `page: number`, `page_size: number`

### `NoteSummaryResponse`
`total: number`, `by_type: Record<string, number>`, `pinned: number`, `archived: number`

---

## 14. Watchlist 관련

### `WatchlistResponse`
`symbols: string[]`, `count: number`

### `WatchlistListCreate`
`name: string`, `description?: string`, `color?: string`, `icon?: string`

### `WatchlistListResponse`
| 필드명 | 타입 |
|--------|------|
| `list_id` | `string` |
| `name` | `string` |
| `description` | `string?` |
| `color` | `string` |
| `icon` | `string?` |
| `symbols` | `string[]` |
| `count` | `number` |

---

## 15. News 관련

### `NewsArticleResponse`
| 필드명 | 타입 |
|--------|------|
| `id` | `number` |
| `title` | `string` |
| `content` | `string \| null` |
| `summary` | `string \| null` |
| `url` | `string` |
| `source` | `string` |
| `published_at` | `string` |
| `symbols` | `string[]` |
| `sentiment` | `string \| null` |
| `sentiment_score` | `number \| null` |

### `NewsListResponse`
`articles: NewsArticleResponse[]`, `total: number`, `page: number`, `page_size: number`

### `TrendingNewsResponse`
`articles: NewsArticleResponse[]`, `trending_symbols: string[]`, `total: number`

---

## 16. Journal 관련

### `JournalEntry` (api-types)
| 필드명 | 타입 |
|--------|------|
| `id` | `number` |
| `entry_id` | `string` |
| `timestamp` | `string` |
| `symbol` | `string` |
| `side` | `string` |
| `quantity` | `number` |
| `price` | `number` |
| `strategy` | `string` |
| `status` | `string` |
| `notes` | `string \| null` |
| `realized_pnl` | `number \| null` |
| `pnl_percentage` | `number \| null` |
| `executed_price` | `number \| null` |
| `commission` | `number \| null` |
| `tax` | `number \| null` |
| `trigger_condition` | `string \| null` |
| `trigger_indicator_values` | `Record<string, number> \| null` |
| `market_conditions` | `Record<string, unknown> \| null` |

### `JournalListResponse`
`total: number`, `entries: JournalEntry[]`

### `JournalEntryCreate`
`symbol: string`, `side: 'BUY' | 'SELL'`, `quantity: number`, `price: number`, `strategy: string`, `notes?: string`, `trigger_condition?: string`, `trigger_indicator_values?: Record<string, number>`, `market_conditions?: Record<string, unknown>`

### `JournalEntryUpdate`
`notes?: string`, `realized_pnl?: number`, `pnl_percentage?: number`, `status?: string`, `executed_price?: number`, `commission?: number`, `tax?: number`

### `EquityCurvePoint`
`date: string`, `cash_balance: number`, `equity: number`, `new_balance: number`

---

## 17. Calculator 관련

### `FeeCalculationRequest`
`symbol: string`, `quantity: number`, `price: number`, `side: 'BUY' | 'SELL'`

### `FeeCalculationResponse`
| 필드명 | 타입 |
|--------|------|
| `commission` | `number` |
| `transaction_tax` | `number` |
| `agricultural_tax` | `number` |
| `exchange_fee` | `number` |
| `total_fees` | `number` |
| `total_cost` | `number` |
| `net_amount` | `number` |
| `effective_fee_rate` | `number?` |
| `order_side` | `string?` |
| `market_code` | `string?` |
| `instrument_type` | `string?` |

### `ProfitLossCalculationRequest`
`buy_price: number`, `buy_quantity: number`, `sell_price: number`, `sell_quantity: number`, `market_code?: string`, `instrument_type?: string`

### `ProfitLossCalculationResponse`
`buy_amount: number`, `sell_amount: number`, `gross_profit: number`, `gross_profit_percent: number`, `buy_fees: number`, `sell_fees: number`, `total_fees: number`, `net_profit: number`, `net_profit_percent: number`, `income_tax_applicable: boolean`, `potential_income_tax: number`

### `BalanceHistoryPoint`
`id: number`, `account_id: number`, `timestamp: string`, `cash_balance: number`, `available_cash: number`, `equity: number | null`, `old_balance: number`, `new_balance: number`, `delta: number`, `reason: string`

---

## 18. Prediction 관련

### `EnsembleScoreResponse`
`symbol: string`, `score: number`, `signal: string`, `confidence: number`, `components: Record<string, number>`, `timestamp: string`

### `ForecastResponse`
`symbol: string`, `current_price: number`, `forecasts: Array<{date: string, predicted_price: number, confidence_low: number, confidence_high: number}>`, `model_accuracy: number`, `timestamp: string`

---

## 19. DLQ 관련

### `DLQTaskItem`
| 필드명 | 타입 |
|--------|------|
| `task_id` | `string` |
| `task_type` | `string` |
| `error_message` | `string` |
| `error_category` | `'transient' \| 'retriable' \| 'permanent' \| 'unknown'` |
| `retry_count` | `number` |
| `max_retries` | `number` |
| `created_at` | `string` |
| `failed_at` | `string` |
| `status` | `'pending' \| 'abandoned'` |

### `DLQStats`
`pending_count: number`, `abandoned_count: number`, `scheduled_count: number`, `total: number`

### `DLQTaskListResponse`
`pending: DLQTaskItem[]`, `abandoned: DLQTaskItem[]`, `stats: DLQStats`

### `DLQReplayResponse`
`success: boolean`, `replayed_count: number`, `total_requested: number`, `message: string`

---

## 20. Earnings / Disclosure 관련

### `EarningsSummary`
`symbol: string`, `company: string | null`, `year: number`, `quarter: number`, `summary: string | null`, `highlights: string[] | null`, `outlook: string | null`, `source: string | null`, `generated_at: string | null`, `error: string | null`

### `Disclosure`
`id: number`, `title: string`, `url: string | null`, `source: string | null`, `author: string | null`, `published_at: string | null`

### `DisclosureListResponse`
`symbol: string`, `total: number`, `disclosures: Disclosure[]`

---

## 21. Corporate Action 관련

### `CorporateAction`
| 필드명 | 타입 |
|--------|------|
| `id` | `number` |
| `symbol` | `string` |
| `action_type` | `CorporateActionType` |
| `ex_date` | `string \| null` |
| `record_date` | `string \| null` |
| `payment_date` | `string \| null` |
| `split_ratio` | `number \| null` |
| `dividend_amount` | `number \| null` |
| `dividend_currency` | `string \| null` |
| `stock_dividend_ratio` | `number \| null` |
| `rights_ratio` | `number \| null` |
| `subscription_price` | `number \| null` |
| `bonus_ratio` | `number \| null` |
| `adjustment_factor` | `number \| null` |
| `is_processed` | `boolean` |
| `source` | `string \| null` |
| `notes` | `string \| null` |

### `CorporateActionsListResponse`
`symbol: string`, `total: number`, `actions: CorporateAction[]`

---

## 22. System / Admin 관련

### `SystemMetrics`
`cpu_usage: number`, `memory_usage: number`, `disk_usage: number`, `active_connections: number`, `uptime_seconds: number`, `timestamp: string`

### `AdminHealthResponse`
| 필드명 | 타입 |
|--------|------|
| `status` | `string` |
| `database` | `{status: string; pool_size: number; active_connections: number}` |
| `redis` | `{status: string; used_memory: number; connected_clients: number}` |
| `uptime_seconds` | `number` |
| `timestamp` | `string` |

### `HealthCheckResponse`
`status: string`, `timestamp: string`, `services: Record<string, string>`

### `SystemInfoResponse`
`service_name: string`, `version: string`, `environment: string`, `uptime_seconds: number`, `start_time: string`

### `CacheFlushResponse`
`success: boolean`, `keys_deleted: number`, `message: string`

### `ConfigUpdateRequest`
`key: string`, `value: string | boolean | number`

### `ConfigUpdateResponse`
`success: boolean`, `key: string`, `old_value: string | boolean | number | null`, `new_value: string | boolean | number`, `message: string`

### `CircuitBreakerStatusResponse`
`name: string`, `state: 'OPEN' | 'CLOSED' | 'HALF_OPEN'`, `failure_count: number`, `success_count: number`, `last_failure_time: number | null`, `is_open: boolean`, `is_closed: boolean`

### `CircuitBreakerResetResponse`
`name: string`, `previous_state: string`, `current_state: string`, `message: string`

### `CrawlerLog`
`id: string`, `timestamp: string`, `level: 'DEBUG' | 'INFO' | 'WARNING' | 'ERROR' | 'CRITICAL'`, `message: string`, `source: string`, `module?: string`, `line_number?: number`, `metadata?: Record<string, any>`

---

## 23. Rebalance 관련

### `RebalanceRequest`
`target_allocations: {symbol: string; target_weight: number}[]`, `account_number: string`

### `RebalanceResponse`
`orders_to_execute: {symbol: string; action: 'BUY' | 'SELL'; quantity: number; current_weight: number; target_weight: number}[]`, `total_estimated_cost: number`, `total_estimated_fees: number`

---

## 24. Dashboard 관련

### `DashboardSummaryResponse`
| 필드명 | 타입 |
|--------|------|
| `balance` | `any \| null` |
| `positions` | `any[]` |
| `recent_orders` | `any[]` |
| `filled_orders` | `any[]` |
| `strategies` | `any[]` |
| `bot_status` | `any \| null` |
| `win_rate` | `{rate: number; wins: number; losses: number; total: number; total_profit: number} \| null` |
| `errors` | `Record<string, string>` |

---

## 25. Generic 관련

### `SuccessResponse<T>`
`success: boolean`, `message: string`, `data?: T | null`

### `ApiResponse<T>`
`success: boolean`, `data?: T`, `error?: string`, `message?: string`

### `PaginatedResponse<T>`
`items: T[]`, `total: number`, `page: number`, `page_size: number`, `total_pages: number`

---

## 26. KIS 전용 타입 (`kis.ts`)

### `KisApiError`
```typescript
class KisApiError extends Error {
  status?: number;
  code?: string;
}
```

### `KisWsType`
`category: string`, `name: string`, `description: string`, `tr_id: string`

### `KisWsTypesResponse`
`total: number`, `categories: string[]`, `types: KisWsType[]`

---

## 27. MultiTimeframe 관련

### `MultiTimeframeRequest`
`symbol: string`, `timeframes: string[]`

### `MultiTimeframeResponse`
`symbol: string`, `data: {timeframe: string; indicators: StockIndicators}[]`

---

## 28. ELK / Elasticsearch 관련 ★NEW v3.18

> API 클라이언트: `esAlertsApi` in `@/lib/api/client.ts`

### `esAlertsApi.searchLogs()` Response
`total: number`, `logs: LogEntry[]`, `took_ms: number`

**LogEntry**: `timestamp: string`, `service: string`, `level: string`, `logger_name?: string`, `message: string`, `trace_id?: string`, `http_method?: string`, `http_path?: string`, `http_status?: number`, `duration_ms?: number`, `error_type?: string`, `error_traceback?: string`

### `esAlertsApi.getLogStats()` Response
`total_logs: number`, `levels: {level: string, count: number}[]`, `services: {service: string, count: number}[]`, `error_rate_percent: number`, `took_ms: number`

### `esAlertsApi.getErrorSummary()` Response
`total_errors: number`, `errors: {message: string, count: number, service: string, last_seen: string}[]`, `took_ms: number`

### `esAlertsApi.getAnomalies()` Response
`anomalies: AnomalyRecord[]`, `took_ms: number`

**AnomalyRecord**: `timestamp: string`, `job_id: string`, `record_score: number`, `bucket_span: number`, `result_type: string`, `function_description?: string`, `field_name?: string`, `partition_field_value?: string`, `typical?: number[]`, `actual?: number[]`, `is_interim: boolean`

### `esAlertsApi.getAnomalyStats()` Response
`total_anomalies_24h: number`, `critical_count: number`, `warning_count: number`, `info_count: number`, `top_services: {service: string, count: number}[]`, `took_ms: number`

### `esAlertsApi.searchBacktests()` Response
`total: number`, `results: {id: string, strategy_name: string, symbol: string, total_return: number, sharpe_ratio: number, max_drawdown: number, trade_count: number, start_date: string, end_date: string}[]`, `took_ms: number`

### `esAlertsApi.getMarketStats()` Response
`symbols: string[]`, `days: number`, `stats: {symbol: string, avg_close: number, max_high: number, min_low: number, total_volume: number, data_points: number, volatility: number}[]`, `took_ms: number`

### `newsSearchApi.globalSearch()` Response
`total: number`, `results: {source: string, id: string, title: string, snippet: string, timestamp: string, score: number}[]`, `took_ms: number`

### `newsSearchApi.getSentimentTrend()` Response
`symbol?: string`, `interval: string`, `data_points: {timestamp: string, positive: number, negative: number, neutral: number, avg_score: number}[]`, `took_ms: number`

### `newsSearchApi.searchJournal()` Response
`total: number`, `entries: {id: string, timestamp: string, symbol: string, action: string, trigger_condition: string, notes: string, pnl?: number, highlight?: string}[]`, `took_ms: number`
