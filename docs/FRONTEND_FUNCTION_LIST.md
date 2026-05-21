# Frontend Architecture -- KIS Trading Platform

**Version**: 3.18.0 | **Framework**: Next.js 16.2 (App Router) | **Updated**: 2026-05-20

> API 엔드포인트 명세는 [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) 참조.  
> UI 레이아웃/탭 매핑 상세는 [FRONTEND_DESIGN_SPEC.md](FRONTEND_DESIGN_SPEC.md) 참조.  
> **이 문서가 Hook 수/컴포넌트 수/스토어 구조의 SSOT(Single Source of Truth)입니다.**

---

## Tech Stack

| Category | Technology |
|----------|-----------|
| Framework | Next.js 16.2.2 (App Router, RSC) |
| UI Library | React 19.2 |
| Styling | TailwindCSS 3.4 + Radix UI (shadcn/ui) |
| State | Zustand 4.5 (client) + React Query 5.20 (server) |
| Charts | Lightweight Charts 4.1 (TradingView-style), Recharts 2.12 |
| WebSocket | Native WebSocket (auto-reconnect) |
| Type Safety | TypeScript 5+ |
| Testing | Jest 29, React Testing Library 14, Playwright 1.42 |

---

## Directory Structure

```
frontend/src/
├-- app/                        # Next.js 16 App Router (23 routes)
|   ├-- login/
|   ├-- register/
|   ├-- forgot-password/
|   ├-- reset-password/
|   ├-- verify-email/
|   ├-- dashboard/              # 메인 대시보드
|   ├-- intelligence/           # AI/시장분석 통합 페이지 (탭 기반)
|   ├-- market/                 # 마켓 분석 페이지
|   ├-- recommendations/        # AI 추천종목 (※ intelligence 페이지에도 통합)
|   ├-- prediction/             # AI 예측 (※ intelligence 페이지에도 통합)
|   ├-- terminal/               # 트레이딩 터미널 (주문/포지션)
|   ├-- portfolio/              # 포트폴리오
|   ├-- strategy/               # 전략 관리
|   |   ├-- new/                # 새 전략 생성
|   |   └-- optimize/           # 전략 최적화
|   ├-- admin/                  # 관리자 페이지
|   ├-- bot/                    # 봇 제어 페이지
|   ├-- journal/                # 매매일지 페이지
|   ├-- paper/                  # 모의투자 페이지
|   ├-- reports/                # 리포트 페이지
|   ├-- status/                 # 시스템 상태 페이지
|   └-- settings/               # 설정
|
├-- middleware.ts                # Edge 미들웨어 (서버 사이드 인증 가드 + redirect 보존)
|
├-- components/                 # React Components (~139)
|   ├-- ui/                     # Radix UI primitives (Button, Dialog, Tabs, Card, ...)
|   ├-- charts/                 # 차트 (Candlestick, BacktestChart)
|   ├-- dashboard/              # 대시보드 위젯 (9개: dashboard-widget-grid, CrawlerStatus, favorites-widget, MarketOverview, TopMovers, stat-card, sparkline-chart, quick-actions, portfolio-heatmap)
|   ├-- trading/                # 주문 UI + KIS/LS 통합 패널 (18개)
|   |   ├-- OrderEntryForm, OrderBookWidget, PositionsTable
|   |   ├-- OneClickTradingPanel, TradingModeToggle, StockSymbolCombobox
|   |   ├-- FundamentalsPanel, QuickOrderBar
|   |   ├-- LsTerminalEnhanced           # LS 터미널 심화
|   |   ├-- LsDataPanel                  # LS 데이터 패널
|   |   ├-- BondsTradingPanel             # 채권 매매 패널
|   |   ├-- OverseasTradingPanel          # 해외주식 LS 시세/차트
|   |   ├-- DerivativesTradingPanel       # 파생상품 LS 매트릭스/Greeks/OI
|   |   ├-- TerminalSupplementary         # 터미널 보조분석
|   |   ├-- OverseasSupplementary         # 해외주식 보조분석
|   |   ├-- OverseasFuturesSupplementary  # 해외선물 보조분석
|   |   ├-- DerivativesSupplementary      # 파생상품 보조분석
|   |   └-- HotStocksPanel                # 핫종목 패널 (AI Top30 + 보유포지션, 필터/컴팩트 모드)
|   ├-- intelligence/           # AI 탭 + 위젯 (21개, 보조분석 mega-tab에 통합)
|   |   ├-- tabs/ (7): AIAnalysisTab, BriefingTab, CalendarTab, ConsensusTab,
|   |   |              NewsTab, OpportunitiesTab, ScannerTab
|   |   └-- widgets/ (14): AnomalyAlertPanel, CandlestickMiniChart, DisclosureTimeline,
|   |                  ForecastChart, InstitutionalFlowChart, IntelligenceDashboard,
|   |                  MarketHeatmapTab, MultiTimeframePanel, OrderBookDepth,
|   |                  SentimentTrendChart, SignalRadarChart, StockComparisonView,
|   |                  VolatilityBand, WatchlistAISummary
|   ├-- portfolio/              # 포트폴리오 (7개, 보조분석 mega-tab에 통합)
|   |   ├-- PortfolioHoldingsContent, PortfolioHeatmap, CorrelationMatrixPanel
|   |   ├-- RiskDashboard, PortfolioRiskEnhanced, DividendTab
|   |   └-- PortfolioSupplementary        # 포트폴리오 보조분석
|   ├-- strategy/               # 전략 (11개, 보조분석 mega-tab에 통합)
|   |   ├-- strategy-card, backtest-dashboard, BacktestReport, OptimizationHeatmap
|   |   ├-- StrategyComparison, PositionSizingPanel, AlgoExecutionPanel
|   |   ├-- bot-status-monitor, live-logs
|   |   ├-- strategy-config-modal         # 전략 설정 모달 (백엔드 스키마 기반 동적 파라미터 폼, 그룹별 접기/펼치기, meta_strategy 포함 7종)
|   |   └-- StrategySupplementary          # 전략 보조분석
|   ├-- market/                 # 시장분석 (8개, 보조분석 mega-tab에 통합)
|   |   ├-- LsMarketPanel, LsConditionSearchPanel, ShortSellCreditPanel
|   |   ├-- EtfElwPanel, WsTypesPanel
|   |   ├-- ElwSupplementary              # ELW 보조분석
|   |   ├-- EtfSupplementary              # ETF 보조분석
|   |   └-- MarketSupplementary           # 시장 보조분석
|   ├-- recommendations/        # AI 추천종목 (2개)
|   |   ├-- RecommendationDetailPanels
|   |   └-- RecommendationsSupplementary  # 추천 보조분석 (3탭)
|   ├-- views/                  # 페이지 레벨 컴포넌트 (10개)
|   |   └-- AccountPage, AdminPage, AlertsPage, BotPage, JournalPage,
|   |       NotificationsPage, PaperTradingPage, RebalancePage, ReportsPage, StatusPage
|   ├-- layout/                 # Header, Sidebar, ConnectionStatusBanner, CommandPalette
|   ├-- errors/                 # ErrorBoundary
|   ├-- admin/                  # 관리자 UI (SystemHealth, CircuitBreaker, Users, DLQ, Config)
|   ├-- ai/                     # AI 서비스 UI (AITradeExplainerModal)
|   ├-- auth/                   # 인증 UI (RequireScope)
|   ├-- performance/            # 성과 시각화 (WebVitalsInitializer)
|   ├-- reporting/              # 리포트 (PnLCalendar, FeeAnalysis, ExportCenter, InlineExportButton, InvestmentPnLCalendarView)
|   ├-- providers/              # 글로벌 프로바이더 (StoreHydration, RealtimeBridge, ConnectionMonitor, PreferencesSync)
|   ├-- settings/               # 설정 UI (Theme, KISIntegration, Security)
|   └-- system/                 # 시스템 모니터링 (LogViewerWidget, KibanaPanel)
|
├-- lib/                        # Libraries
|   ├-- api/                    # API 클라이언트 (10 파일)
|   |   ├-- index.ts            # Central export
|   |   ├-- client.ts           # Backend API (21 모듈)
|   |   ├-- auth.ts             # 인증
|   |   ├-- ai.ts               # LLM 서비스
|   |   ├-- crawler.ts          # 크롤러
|   |   ├-- bot.ts              # 봇 제어
|   |   ├-- kis.ts              # KIS OpenAPI 직접 호출 (6 모듈, ~222 함수)
|   |   ├-- ls.ts               # LS증권 OpenAPI 직접 호출 (10 모듈, ~144 함수)
|   |   ├-- prediction.ts       # ML 예측 서비스 (4 함수)
|   |   └-- config.ts           # API 설정
|   ├-- socket.tsx              # WebSocket Provider
|   ├-- hooks/                  # Custom hooks (19 files)
|   |   ├-- query-keys.ts       # 중앙 캐시 키 레지스트리
|   |   ├-- use-queries.ts      # Barrel re-export (모든 도메인 hooks 통합)
|   |   ├-- use-intelligence-queries.ts  # AI/뉴스/감성 hooks (19)
|   |   ├-- use-market-queries.ts        # 시장 데이터 hooks (22)
|   |   ├-- use-prediction-queries.ts    # ML 예측 hooks (5)
|   |   ├-- use-portfolio-queries.ts     # 포트폴리오 hooks (8)
|   |   ├-- use-social-queries.ts        # 관심종목/알림/노트 hooks (24)
|   |   ├-- use-stock-queries.ts         # 종목 데이터 hooks (8)
|   |   ├-- use-strategy-queries.ts      # 전략/봇 hooks (26)
|   |   ├-- use-system-queries.ts        # 시스템/관리자 hooks (34)
|   |   ├-- use-trading-queries.ts       # 매매/주문 hooks (23)
|   |   ├-- use-order-execution.ts       # 주문 실행 공통 훅 (1) — OrderEntryForm/OneClick/QuickOrder 공유
|   |   ├-- use-kis-queries.ts           # KIS OpenAPI hooks (151)
|   |   ├-- use-ls-queries.ts            # LS OpenAPI hooks (135)
|   |   ├-- use-unified-positions.ts     # 통합 포지션 hook (1)
|   |   ├-- use-unified-query.ts         # 통합 쿼리 hook (1)
|   |   ├-- use-hot-stocks.ts            # 핫종목 (AI Top30 + 보유포지션) hook (1)
|   |   ├-- useConnectionMonitor.ts      # 연결 상태 모니터링
|   |   └-- useWebSocket.ts             # WebSocket hook
|   ├-- utils.ts                # 유틸리티
|   ├-- utils/
|   |   └-- kis-unwrapper.ts    # KIS API 응답 언래핑 유틸 (unwrapKisData, extractKisSymbols)
|   └-- query-client.ts         # React Query 설정
|
├-- stores/                     # Zustand (8 stores)
|   ├-- auth-store.ts
|   ├-- trading-store.ts
|   ├-- realtime-store.ts
|   ├-- ui-store.ts
|   ├-- connection-store.ts
|   ├-- user-settings-store.tsx
|   ├-- optimization-store.ts
|   └-- theme-store.ts
|
├-- types/                      # TypeScript 타입 정의
└-- __tests__/                  # Jest 테스트 (24 unit + 2 store = 26)
```

---

## Sidebar Navigation (5-Category, 7 items)

`constants/index.ts`의 `ALL_NAV_ITEMS` / `NAV_CATEGORIES` 기준.
FRONTEND_DESIGN_SPEC.md §3.1 기준 정렬.

| 카테고리 | 카테고리 아이콘 | 항목 | 경로 | 아이콘 |
|----------|----------------|------|------|--------|
| dashboard (📊) | LayoutDashboard | 대시보드 | `/dashboard` | LayoutDashboard |
| trading (⚡) | TrendingUp | 터미널 | `/terminal` | TrendingUp |
| | | 포지션 | `/portfolio` | PieChart |
| research (🧠) | Sparkles | AI 인텔리전스 | `/intelligence` | Sparkles |
| | | 스캐너 | `/market` | Target |
| algo (🤖) | FlaskConical | 전략 | `/strategy` | FlaskConical |
| system (⚙️) | Settings | 설정 | `/settings` | Settings |

> **v3.15 변경**: 백테스팅/분석/봇제어 독립 항목 제거 → 전략 페이지 내 서브탭으로 통합
> **v3.16 변경**: 주문(`/terminal?tab=orders`), 뉴스(`/intelligence?tab=news`) 독립 항목 제거 → 각 페이지 내 서브탭으로 접근
> **v3.17 변경**: 인텔리전스 페이지 대폭 단순화 — 3 mega-tab(9 서브탭) → 2 mega-tab(3 서브탭). AI·분석 탭은 서브탭 없이 단일 통합(종합분석+컨센서스+추천+예측+스캐너+위젯). Kronos+Prophet 앙상블 예측 반영

---

## Page Routes (23 routes)

### Public (6 routes)
| Route | Description |
|-------|-------------|
| `/` | 루트 (리다이렉트) |
| `/login` | 로그인 |
| `/register` | 회원가입 |
| `/forgot-password` | 비밀번호 재설정 요청 |
| `/reset-password` | 비밀번호 재설정 |
| `/verify-email` | 이메일 인증 |

### Protected (17 routes)
| Route | Description | Key Features |
|-------|-------------|-------------|
| `/dashboard` | 메인 대시보드 | 실시간 시세, P&L 차트, 포트폴리오 히트맵, 크롤러 상태, **핵종목 패널**, KIS 체결 fallback, 잔고 스냅샷 기반 자산추이 |
| `/intelligence` | AI/시장 분석 통합 | **v3.17**: 2 mega-tab × 3 서브탭. 시장·뉴스(브리핑/뉴스·공시), AI·분석(단일 통합 페이지: 종합분석+컨센서스+추천+예측+스캐너+위젯). **핫종목 사이드바** (desktop lg+) |
| `/terminal` | 트레이딩 터미널 | Flat 14 탭: 포지션·주문, 시장, 재무, 투자자, KIS데이터, 호가, 시간외, 해외, 파생, 채권, LS터미널, LS데이터, AI추천, **핫종목** |
| `/portfolio` | 포트폴리오 | 4 mega-tab 그룹: 종합잔고(holdings — 보유+계좌동기화+KIS잔고/체결+청산+히트맵 통합), 손익성과(risk/enhanced-risk/correlation), 보고서분석(investment-calendar/calendar/export/fees — ReportsPage 중첩 해소), 권리배당(dividend/rebalance). **핫종목 사이드바** (보유종목 필터) |
| `/strategy` | 전략 관리 | 2 mega-tab 그룹: 전략연구소(strategies/analysis/tools), 트레이딩봇(execution). **핫종목 사이드바** (추천종목 필터) |
| `/strategy/new` | 새 전략 생성 | 3단계 위저드 (유형→구성→배포), 백엔드 스키마 기반 동적 파라미터 폼, 서브전략 선택기, KIS 조건검색 종목 발굴 |
| `/strategy/optimize` | 전략 최적화 | 파라미터 그리드 서치, 최적화 히트맵 |
| `/market` | 마켓 분석 | 4 mega-tab 그룹: 시장업종(gainers/losers/active/heatmap/sectors/macro/calendar), 순위랭킹(kis-ranking/short-credit), 수급동향(flow/ws-types), 검색특화(condition-search/etf-elw). **핫종목 사이드바** (클릭→터미널 이동) |
| `/recommendations` | AI 추천종목 | DART 공시 + 뉴스 감성 + AI 스코어 종합 추천 (※ intelligence 페이지에도 통합) |
| `/prediction` | AI 예측 | 종합 AI 스코어(Kronos+Prophet 앙상블), **30일 예측 차트(AreaChart: 과거 실제/적합 + 미래 예측 + 신뢰구간)**, 시계열 예측 5일 상세, 이상 탐지, **추천 종목 자동 로드 + 배치 스캔** (※ intelligence 페이지에도 통합) |
| `/admin` | 관리자 | 시스템 제어, 사용자 관리, DLQ, 설정 |
| `/bot` | 봇 제어 | 시작/중지, 모드 전환, 상태 모니터링 |
| `/journal` | 매매일지 | 거래 기록, 메모, 분석 |
| `/paper` | 모의 투자 | KIS 모의투자 / 로컬 시뮬레이션 대시보드 |
| `/reports` | 리포트 | P&L, 수수료 리포트, CSV 내보내기 |
| `/status` | 시스템 상태 | 시스템 헬스체크 및 연결 상태 확인 |
| `/settings` | 설정 | 테마, 알림, KIS 연동, AI 모델, 시스템 상태, **시스템 로그(ELK)**, **Kibana 대시보드** |

### View Components (`components/views/`)
대시보드 레이아웃 내에서 렌더링되는 뷰 컴포넌트:

| Component | Description |
|-----------|-------------|
| `AccountPage` | 계좌 관리 (KIS 동기화, 잔고) |
| `AdminPage` | 관리자 UI (시스템 제어, 사용자 관리) |
| `AlertsPage` | 가격 알림 CRUD |
| `BotPage` | 봇 제어 UI (시작/중지, 모드 전환) |
| `JournalPage` | 매매일지 UI |
| `NotificationsPage` | 알림 히스토리 |
| `PaperTradingPage` | 모의 투자 시뮬레이션 UI |
| `RebalancePage` | 포트폴리오 리밸런싱 |
| `ReportsPage` | P&L, 수수료 리포트, CSV |
| `StatusPage` | 시스템 상태/헬스체크 |

---

## API Client Modules (`lib/api/`)

### 1. auth.ts -- 인증
```typescript
authApi.login(username, password)     // -> TokenWithRefresh
authApi.logout()                       // -> 토큰 폐기
authApi.refreshToken(refresh_token)    // -> Token
authApi.getCurrentUser()               // -> User
authApi.logoutAll()                     // -> 전체 세션 무효화
```

### 2. client.ts -- Backend API (21 모듈)
```typescript
// Stock API
stockApi.getQuote(symbol)              // -> QuoteResponse
stockApi.search(query, limit)          // -> SearchResult[]
stockApi.getStockSummaries(symbols[])  // -> StockSummaryData[]
stockApi.getIndicators(symbol)         // -> TechnicalIndicators

// Trading API
tradingApi.createOrder(order)          // -> OrderResponse (Idempotency 자동)
tradingApi.cancelOrder(order_id)       // -> Success
tradingApi.getOrders(filters)          // -> OrderResponse[]
tradingApi.rebalance(request)          // -> RebalancingResponse

// Market API
marketApi.getOverview()                // -> MarketOverview
marketApi.getSectors()                 // -> SectorPerformance[]
marketApi.getCorrelation(symbols)      // -> CorrelationMatrix
marketApi.getTopMovers(limit)          // -> TopMover[]
```

**21 Modules**: `stockApi`, `accountApi`, `newsSearchApi`, `tradingApi`, `marketApi`, `strategyApi`, `calculatorApi`, `adminApi`, `circuitBreakerApi`, `healthCheck`, `botApi`, `systemApi`, `reportingApi`, `exportApi`, `portfolioApi`, `userApi`, `marketDataApi`, `logsApi`, `alertsApi`, `notesApi`, `watchlistApi`

### 3. ai.ts -- LLM 서비스
```typescript
aiApi.generateInsights(request?)       // -> InsightResponse
aiApi.getRecommendations(request?)     // -> StockRecommendation[]
aiApi.getOpportunities(min_score)      // -> Opportunity[]
aiApi.explainTrade(order_id)           // -> TradeExplanation
aiApi.getSentimentHistory({hours})     // -> SentimentHistoryData
aiApi.getBriefing(targetDate?)         // -> BriefingResponse
```

### 4. crawler.ts / 5. bot.ts
```typescript
crawlerApi.getLatestNews(params)       // -> NewsListResponse
crawlerApi.getHealth()                 // -> HealthStatus

botApi.getHealth()                     // -> HealthStatus
botApi.getInfo()                       // -> BotInfo
botApi.start(params?)                  // -> Status
botApi.stop()                          // -> Status
botApi.getStatus()                     // -> BotStatus
botApi.getJournal(params?)             // -> JournalEntry[]
botApi.getPositions()                  // -> Position[]
botApi.getRiskStatus()                 // -> RiskStatus
botApi.calculatePositionSize(params)   // -> PositionSizing
botApi.getAlgorithms()                 // -> Algorithm[]
botApi.simulateExecution(params)       // -> SimulationResult
```

### 6. prediction.ts -- AI 예측 서비스 (Kronos + Prophet 앙상블)
```typescript
predictionApi.getEnsembleScore(symbol)   // -> EnsembleScoreResponse (종합 AI 스코어)
predictionApi.getBatchScores(request)     // -> EnsembleScoreResponse[] (일괄 스코어)
predictionApi.getForecast(symbol, days)   // -> ForecastResponse (Prophet 시계열 예측)
predictionApi.getAnomalyAlerts(symbol)   // -> AnomalyAlertResponse[] (이상탐지)
```
> ML 시그널: Kronos-mini (4.1M params, K-line Foundation Model) → 5일 OHLCV 예측 → 수익률 → 0~100 점수
> 시계열 차트: Prophet (yearly_seasonality 자동 판단, CI ±30% 클램핑) / ARIMA / EMA fallback

### 7. kis.ts -- KIS OpenAPI 직접 호출 (6 모듈, ~222 함수)

> 백엔드 `/api/v1/kis/*` 라우터를 통해 KIS OpenAPI를 프록시 호출합니다.

| Module | Methods | Description |
|--------|---------|-------------|
| `kisDomesticApi` | ~111 | 국내주식 시세/호가/투자자/순위/재무/신용/KSD/업종/조건검색/관심종목/계좌/주문 |
| `kisBondApi` | 15 | 채권 시세/호가/차트/발행정보/잔고/체결/매매 |
| `kisFuturesApi` | 23 | 선물옵션 시세/호가/차트/전광판/잔고/결제/야간 |
| `kisOverseasApi` | 47 | 해외주식 시세/차트/뉴스/잔고/주문/예약 + 해외선물 |
| `kisElwApi` | 21 | ELW 비교/조건검색/지표/민감도/변동성/LP/거래량 |
| `kisEtfApi` | 5 | ETF 구성종목/시세/NAV |

### 7. ls.ts -- LS증권 OpenAPI 직접 호출 (10 모듈, ~144 함수)

> 백엔드 `/api/v1/ls/*` 라우터를 통해 LS OpenAPI를 프록시 호출합니다.

| Module | Methods | Description |
|--------|---------|-------------|
| `lsMarketApi` | 25 | 호가/시세/피봇/시간체결/관리종목/경고종목/상하한가 등 |
| `lsChartApi` | 8 | 투자자매매/주봉/틱/분봉/전종목/인트라데이 차트 |
| `lsRankingApi` | 16 | 등락률/거래량/거래대금/급등/급락/테마/조건검색 순위 |
| `lsInvestApi` | 7 | 재무/재무비율/기업정보/뉴스/컨센서스/신용 |
| `lsIndustryApi` | 9 | 업종 시세/마스터/시간/비교/차트 |
| `lsEtcApi` | 25 | 공매도/회원사매매/뉴스/종목마스터 + ELW(12) + ETF(5) + 섹터(4) |
| `lsOverseasApi` | 7 | 해외 시세/검색/마스터/차트 |
| `lsFuturesApi` | 27 | 선물옵션 시세/호가/스프레드/Greeks/매트릭스/투자자/차트 |
| `lsOverseasFuturesApi` | 18 | 해외선물 마스터/시세/호가/체결/OI/차트/옵션/투자자 |
| `lsInvestorApi` | 2 | 시장투자자/외국인 |

---

## State Management (Zustand 8 Stores)

| Store | Key State | Middleware |
|-------|-----------|------------|
| `auth-store` | user, scopes, isAuthenticated, isLoading, error | devtools, immer |
| `trading-store` | tradingMode, portfolio, positions, orders, selectedSymbol, orderForm, watchlist | persist, devtools, immer |
| `realtime-store` | connected, connecting, prices, orderBooks(bids/asks+total), subscribedSymbols | devtools, immer |
| `ui-store` | sidebarCollapsed, sidebarOpen, theme, notifications, unreadCount | persist, devtools, immer |
| `connection-store` | services (backend, database, redis, elasticsearch, kisApi, websocket, tradingBot, crawler) | devtools, immer |
| `user-settings-store` | oneClickTrading, defaultOrderQuantity, theme, notifications, risk management | persist |
| `optimization-store` | currentTask, isRunning, progress, results, parameterRanges | devtools |
| `theme-store` | theme, density, chartColorScheme, fontSize, reduceMotion, highContrast, chartDefaults | persist, devtools |

---

## WebSocket Integration

### Provider (`lib/socket.tsx`)
- `ws://localhost:28001/api/v1/ws/market-data` 기본 연결
- Auto-reconnect: exponential backoff (1s -> 2s -> 4s -> ... -> 30s max, 최대 10회)
- Message routing -> Zustand store 업데이트

### Subscribe/Unsubscribe
```typescript
const { subscribe, unsubscribe, isConnected } = useSocket();
subscribe('quote:005930');  // -> {"action":"subscribe","symbol":"005930"}
```

### Channels
| Channel | Data | Update |
|---------|------|--------|
| `quote:{symbol}` | 실시간 시세 | 1-2s |
| `orderbook:{symbol}` | 호가 | Real-time |
| `overseas_price` | 해외주식 실시간 | Delayed |
| `futures_option` | 선물옵션 실시간 | Real-time |
| `portfolio` | 포트폴리오 변경 | On change |
| `alerts` | 알림 트리거 | On trigger |

### KIS WS 구독 유형 조회
- **API**: `GET /api/v1/kis/ws-types?category=domestic_stock`
- **Hook**: `useKisWsTypes(category?)` — `@/lib/hooks/use-kis-queries`
- **컴포넌트**: `WsTypesPanel` — 시장현황 > 실시간 탭
- **7개 카테고리, 60개 구독 유형**: domestic_stock(25), overseas_stock(4), domestic_futureoption(20), overseas_futureoption(4), elw(3), etf(1), bond(3)

---

## React Query Configuration

```typescript
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60 * 1000,       // 1분 fresh
      gcTime: 5 * 60 * 1000,      // 5분 캐시 유지
      retry: 1,
      retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 30000),
    },
  },
});
```

### Key Hooks (`hooks/` -- 17 files, 도메인별 분리)

> `use-queries.ts`는 barrel re-export 파일로 모든 도메인 hooks를 통합 export합니다.
> **총 ~463 hooks** (Backend 176 + KIS 151 + LS 135 + HotStocks 1)

#### use-stock-queries.ts (8 hooks)
| Hook | staleTime | Description |
|------|-----------|-------------|
| `useStockNames(symbols)` | 5분 | 종목명 조회 |
| `useStockHistory(symbol, timeframe)` | 10s | OHLCV 데이터 |
| `useSearchSymbolMappings()` | - | 심볼 매핑 검색 |
| `useSearchStocks(query)` | - | 종목 검색 |
| `useFinancials(symbol)` | - | 재무제표 |
| `useDisclosures(symbol)` | 30s | DART 공시 정보 |
| `useCorporateActions(symbol)` | - | 기업 액션 (배당, 분할 등) |
| `useEarningsSummary(symbol)` | - | 실적 요약 |

#### use-trading-queries.ts (23 hooks)
| Hook | staleTime | Description |
|------|-----------|-------------|
| `useAccountBalance()` | 10s | 계좌 잔고 |
| `usePositions()` | 10s | 포지션 |
| `useOpenOrders()` | 5s | 미체결 주문 |
| `useOrderHistory()` | 30s | 주문 내역 |
| `useFilledOrders()` | - | 체결 내역 |
| `usePlaceOrder()` | mutation | 주문 (Optimistic UI) |
| `useCancelOrder()` | mutation | 주문 취소 |
| `useModifyOrder()` | mutation | 주문 수정 |
| `useJournalEntries()` | - | 매매일지 |
| `useCreateJournalEntry()` | mutation | 일지 생성 |
| `useDeleteJournalEntry()` | mutation | 일지 삭제 |
| `useUpdateJournalEntry()` | mutation | 일지 수정 |
| `useCalculateFees()` | - | 수수료 계산 |
| `useCalculatePnL()` | - | 손익 계산 |
| `useFeeSchedule()` | - | 수수료 스케줄 |
| `useValidateOrder()` | - | 주문 검증 |
| `useRebalance()` | mutation | 리밸런싱 |
| `useAccountSync()` | mutation | 계좌 동기화 (잔고+포지션 invalidate) |
| `useExportOrders()` | mutation | 주문 내보내기 |
| `useExportTrades()` | mutation | 체결 내역 내보내기 |
| `useExportPositions()` | mutation | 포지션 내보내기 |
| `useExportPortfolio()` | mutation | 포트폴리오 내보내기 |
| `useExportPnL()` | mutation | 손익 내보내기 |

#### use-order-execution.ts (1 hook)
| Hook | Description |
|------|-------------|
| `useOrderExecution(symbols, options?)` | 주문 실행 공통 훅. 검증→제출→토스트를 일괄 처리. OrderEntryForm, OneClickTradingPanel, QuickOrderBar에서 공유 |

#### use-intelligence-queries.ts (19 hooks)
| Hook | staleTime | Description |
|------|-----------|-------------|
| `useLatestNews()` | 30s | 최신 뉴스 |
| `useTrendingNews()` | - | 트렌딩 뉴스 |
| `useESNewsSearch()` | - | ES 뉴스 검색 |
| `useNewsSuggest()` | - | 뉴스 자동완성 |
| `useAIBriefing()` | - | AI 마켓 브리핑 |
| `useAIOpportunities()` | - | AI 투자 기회 |
| `useCrawlerRecommendations()` | 30s | AI 추천종목 |
| `useAIInsights()` | - | AI 인사이트 |
| `useSentimentRecent()` | - | 최근 감성분석 |
| `useSentimentHistory()` | - | 감성분석 히스토리 |
| `useAIRecommendations()` | - | AI 추천 |
| `useAnalyzeStock()` | mutation | 종목 AI 분석 |
| `useAITrendingTopics()` | - | AI 트렌딩 토픽 |
| `useAILatestNews()` | - | AI 최신 뉴스 |
| `useExtractEntities()` | mutation | 엔티티 추출 |
| `useNewsSentiment()` | - | 뉴스 감성 |
| `useESSentimentTrend()` | 60s | ES 감성 추세 시계열 ★NEW (ELK) |
| `useGlobalSearch()` | - | 글로벌 통합 검색 (Cmd+K) ★NEW (ELK) |
| `useJournalSearch()` | - | 매매일지 ES 검색 ★NEW (ELK) |

#### use-market-queries.ts (22 hooks)
| Hook | staleTime | Description |
|------|-----------|-------------|
| `useMarketOverview()` | - | 시장 개요 |
| `useMarketGainers()` | - | 상승 종목 |
| `useMarketLosers()` | - | 하락 종목 |
| `useMarketActive()` | - | 거래 활발 종목 |
| `useMarketStatus()` | - | 시장 상태 |
| `useMarketSentiment()` | - | 시장 감성 |
| `useMarketSectors()` | - | 섹터 성과 |
| `useSectorRotation()` | - | 섹터 로테이션 |
| `useVolatility()` | - | 변동성 |
| `useMultiTimeframe()` | - | 멀티 타임프레임 |
| `useOrderBook()` | - | 호가 |
| `useCorrelationMatrix()` | - | 상관관계 매트릭스 |
| `useScanStocks()` | - | 종목 스캔 |
| `useEconomicCalendar()` | - | 경제 캘린더 |
| `useInstitutionalFlow()` | - | 기관/외인 수급 |
| `useSentimentSummary()` | - | 감성 요약 |
| `useSentimentTimeseries()` | - | 감성 시계열 |
| `useYieldCurve()` | - | 수익률 곡선 |
| `useHistoricalSpread()` | - | 히스토리컬 스프레드 |
| `useMarketHeatmap()` | - | 시장 히트맵 |
| `useAnalyzeCointegration()` | mutation | 공적분 분석 |
| `useCompareVolatility()` | mutation | 변동성 비교 |

#### use-prediction-queries.ts
| Hook | Description |
|------|-------------|
| `usePredictionScore(symbol)` | 종목 종합 AI 스코어 (Kronos + Prophet + 기술지표 + 수급 + 감성 6개 시그널 앙상블) |
| `usePredictionBatchScores(symbols)` | 일괄 AI 스코어 (query, 최대 50종목) |
| `usePredictionBatchScoresMutation()` | 일괄 AI 스코어 (mutation, on-demand) |
| `usePredictionForecast(symbol, days)` | 시계열 가격 예측 (Prophet/ARIMA/EMA fallback, 30일 차트용) |
| `usePredictionAnomalies(symbol)` | 뉴스/감성 이상 탐지 |

#### use-portfolio-queries.ts (8 hooks)
| Hook | Description |
|------|-------------|
| `usePortfolioRisk()` | 포트폴리오 리스크 (VaR, Sharpe, MDD) |
| `usePortfolioSummary()` | 포트폴리오 요약 |
| `useTradeMarkers()` | 트레이드 마커 |
| `useEquityCurve()` | 자산 곡선 |
| `usePnLReport()` | P&L 리포트 |
| `useFeeReport()` | 수수료 리포트 |
| `useBalanceHistory()` | 잔고 히스토리 |
| `usePnLCalendar()` | P&L 캘린더 |
| `useInvestmentPnLCalendar()` | 투자 손익 캘린더 (FIFO 기반 거래별 상세/일자별/월별/포트폴리오 요약) |

#### use-social-queries.ts (24 hooks)
| Hook | Description |
|------|-------------|
| `useWatchlist()` | 관심종목 |
| `useAddToWatchlist()` / `useRemoveFromWatchlist()` | 관심종목 CRUD |
| `useWatchlistGroups()` / `useCreateWatchlistGroup()` / `useDeleteWatchlistGroup()` | 관심종목 그룹 |
| `useAlerts()` / `useCreateAlert()` / `useUpdateAlert()` / `useDeleteAlert()` | 알림 CRUD |
| `useNotes()` / `useCreateNote()` / `useUpdateNote()` / `useDeleteNote()` / `useArchiveNote()` / `useTogglePinNote()` | 노트 CRUD |
| `useUserProfile()` / `useUserPreferences()` / `useUpdateProfile()` / `useUpdatePreferences()` | 사용자 프로필 |

#### use-strategy-queries.ts (26 hooks)
| Hook | Description |
|------|-------------|
| `useStrategies()` / `useCreateStrategy()` / `useUpdateStrategy()` / `useDeleteStrategy()` | 전략 CRUD |
| `useStrategySchemas()` | 백엔드 전략 파라미터 스키마 조회 (6종 전략 타입별 파라미터 정의) |
| `useStrategyPerformance()` / `useStrategiesPerformance()` / `useBacktestHistory()` | 전략 성과 |
| `useRunBacktest()` | 백테스트 실행 |
| `useOptimizeStrategy()` | 전략 최적화 |
| `useStartStrategy()` / `useStopStrategy()` / `usePauseStrategy()` | 전략 실행 제어 |
| `useBotStatus()` / `useBotMode()` / `useStartBot()` / `useStopBot()` / `useSetBotMode()` | 봇 제어 |
| `useBotDirectStatus()` / `useBotPositions()` / `useBotJournal()` / `useBotSentiment()` | 봇 상태 |
| `useBotRiskStatus()` / `useBotAlgorithms()` / `useSimulateExecution()` / `useCalculatePositionSize()` | 봇 리스크/알고 |
| `useRecentLogs()` | 최근 로그 |

#### use-system-queries.ts (34 hooks)
| Hook | Description |
|------|-------------|
| `useDetailedHealth()` / `useAdminHealth()` / `useSystemConnections()` | 시스템 헬스 |
| `useSystemAlerts()` / `useMetricsSummary()` / `useSystemVersion()` | 시스템 모니터링 |
| `useCurrentUser()` / `useNotificationSettings()` / `useSendTelegramTest()` | 사용자/알림 |
| `useDLQTasks()` / `useReplayDLQ()` | Dead Letter Queue |
| `useAdminSystemInfo()` / `useAdminUsers()` / `useUpdateConfig()` / `useFlushCache()` / `useMaintenanceMode()` | 관리자 기능 |
| `useCircuitBreakerStatus()` / `useCircuitBreakerHealth()` / `useCircuitBreakerEvents()` | 서킷브레이커 조회 |
| `useResetCircuitBreaker()` / `useResetAllCircuitBreakers()` / `useSetTradingLock()` / `useForceOpenCircuitBreaker()` | 서킷브레이커 제어 |
| `useTradingLockStatus()` | 트레이딩 락 상태 |
| `useCrawlerScheduler()` / `usePipelineRuns()` / `useCrawlerNewsHealth()` | 크롤러 상태 |
| `useTriggerCrawlerTask()` / `useRunRecommendationPipeline()` / `useTriggerNewsCrawl()` | 크롤러 제어 |
| `useCrawlerLogs()` | 크롤러 로그 |
| `useDashboardSummary()` | 대시보드 요약 |

#### useConnectionMonitor.ts / useWebSocket.ts
| Hook | Description |
|------|-------------|
| `useConnectionMonitor()` | 서비스 연결 상태 모니터링 (백엔드, DB, Redis, ES 등) |
| `useWebSocket()` | WebSocket 연결/구독/해제 |
| `useStockPriceStream(symbols)` | 독립 WS — 실시간 시세 + 호가(orderbook→realtime-store 자동 반영) |

#### use-hot-stocks.ts (1 hook)
| Hook | Description |
|------|-------------|
| `useHotStocks()` | AI 추천 Top 30 + 보유 포지션 통합 핫종목 리스트. `HotStock[]` 반환 (symbol, name, source, rank, totalScore, priceChangePct, positionPnlPct). `HotStocksPanel` 컴포넌트에서 사용 |

#### use-kis-queries.ts (151 hooks)

KIS OpenAPI에 대한 React Query 래퍼. `kisQueryKeys` 중앙 캐시 키 시스템 사용.

| Category | Count | Key Hooks |
|----------|-------|-----------|
| 국내 시세/호가 | 13 | `useKisQuote`, `useKisAsking`, `useKisDaily`, `useKisTimeChart`, `useKisVolumePower`, `useKisInvestor`, `useKisMember` |
| 순위/랭킹 | 7 | `useKisFluctuationDetail`, `useKisVolumeSurge`, `useKisNewHighlow`, `useKisTopInterest`, `useKisBulkTrans` |
| 시장/업종/프로그램 | 10 | `useKisExpClosing`, `useKisInvestorDailyMarket`, `useKisProgramToday`, `useKisIndexCategory`, `useKisMarketTime` |
| 재무/신용/KSD | 6 | `useKisFinanceRatio`, `useKisDividendRate`, `useKisDailyCreditBalance`, `useKisKsdDividend` |
| 조건검색/관심종목 | 4 | `useKisPsearchTitle`, `useKisPsearchResult`, `useKisInterestGroups`, `useKisInterestStocks` |
| 계좌/주문/체결 | 10 | `useKisBalance`, `useKisAccountFull`, `useKisCcnl`, `useKisDailyCcld`, `useKisOrderCash` (mutation) |
| 시간외 시세 | 3 | `useKisOvertimePrice`, `useKisOvertimeFluctuation`, `useKisOvertimeVolume` |
| 채권 | 5 | `useKisBondPrice`, `useKisBondBalance`, `useKisBondAsking`, `useKisBondDailyChart`, `useKisBondIssueInfo` |
| 선물옵션 | 16 | `useKisFuturesPrice`, `useKisFuturesBalance`, `useKisFuturesAsking`, `useKisFuturesExpPrice`, `useKisFuturesNgtBalance` |
| 해외주식 | 17 | `useKisOverseasPrice`, `useKisOverseasBalance`, `useKisOverseasPriceDetail`, `useKisOverseasAsking`, `useKisOverseasNews` |
| 해외선물 | 5 | `useKisOverseasFuturesPrice`, `useKisOverseasFuturesBalance`, `useKisOverseasFuturesCcnl` |
| ELW | 7 | `useKisElwIndicatorRank`, `useKisElwVolumeRank`, `useKisElwSensitivityRank`, `useKisElwLpTradeTrend` |
| ETF | 6 | `useKisEtfPrice`, `useKisEtfComponents`, `useKisEtfNavDaily`, `useKisEtfDailyChart` |
| 보조분석 (투자자/회원사) | 6 | `useKisFrgnmemPchsTrend`, `useKisInvestorTrendEstimate`, `useKisHtsTopView` |
| 보조분석 (계좌/리스크) | 6 | `useKisSellAvailable`, `useKisCreditByCompany`, `useKisProfitAssetIndex`, `useKisFuturesDeposit` |
| 보조분석 (투자의견/기술지표) | 6 | `useKisInvestOpbysec`, `useKisIndicatorTrendDaily`, `useKisCompareStocks`, `useKisNewlyListed` |
| 보조분석 (변동성/종목검색/KSD) | 5 | `useKisVolatilityTrendDaily`, `useKisSensitivityTrendDaily`, `useKisKsdListInfo`, `useKisMultiPrice` |
| 기타 (시장 인프라) | 22 | `useKisBalanceRlzPl`, `useKisViStatus`, `useKisTradeTurnover`, `useKisCompProgramDaily` 외 |

#### use-ls-queries.ts (135 hooks)

LS증권 OpenAPI에 대한 React Query 래퍼. `lsQueryKeys` 중앙 캐시 키 시스템 사용.

| Category | Count | Key Hooks |
|----------|-------|-----------|
| 터미널 기본 | 13 | `useLsOrderbook`, `useLsPrice`, `useLsPivot`, `useLsTimeTrade`, `useLsTradeStrength`, `useLsManagedStocks` |
| 차트 | 8 | `useLsStockChart`, `useLsTickChart`, `useLsMinuteChart`, `useLsWeeklyMonthlyChart`, `useLsIntradayChart` |
| 순위/랭킹 | 12 | `useLsPriceChange`, `useLsVolumeRank`, `useLsAmountRank`, `useLsPriceSurge`, `useLsThemeGroup` |
| 기업정보 | 6 | `useLsFinancial`, `useLsFinancialRatio`, `useLsCompany`, `useLsNewsStock`, `useLsConsensus`, `useLsCredit` |
| 업종 | 9 | `useLsIndustryList`, `useLsIndustryMaster`, `useLsIndustryPrice`, `useLsIndustryDailyChart`, `useLsIndustryTime` |
| 수급/뉴스 | 3 | `useLsShortSell`, `useLsBrokerTrade`, `useLsNews` |
| ELW | 12 | `useLsElwCurrent`, `useLsElwSensitivity`, `useLsElwSearch`, `useLsElwOrderbook`, `useLsElwLpOrderbook` |
| ETF | 5 | `useLsEtfCurrent`, `useLsEtfNav`, `useLsEtfComponents`, `useLsEtfTrackingError`, `useLsEtfTimeTrade` |
| 섹터 | 3 | `useLsSectorList`, `useLsSectorStocks`, `useLsSectorPrice` |
| 해외주식 | 6 | `useLsOverseasPrice`, `useLsOverseasDailyChart`, `useLsOverseasMaster`, `useLsOverseasTickChart` |
| 선물옵션 | 21 | `useLsFuturesPrice`, `useLsFuturesOrderbook`, `useLsOptionMatrix`, `useLsOptionGreeks`, `useLsFuturesSpread` |
| 해외선물 | 16 | `useLsOverseasFuturesMaster`, `useLsOverseasFuturesOrderbook`, `useLsOverseasFuturesOi`, `useLsOverseasOptionPrice` |
| 보조분석 (시세확장) | 8 | `useLsMinutePrice`, `useLsDailyTick`, `useLsPeriodPrice`, `useLsAfterHoursSingle`, `useLsMultiTime` |
| 보조분석 (순위확장) | 5 | `useLsChangeRatioRank`, `useLsExpectedVolumeRank`, `useLsLowLiquidity`, `useLsStockSearch` |
| 보조분석 (투자자/회원사) | 3 | `useLsMarketInvestor`, `useLsInvestorTradeChart`, `useLsBrokerSummary` |
| 보조분석 (차트확장) | 2 | `useLsAllStockChart`, `useLsIntradayChart` |
| 보조분석 (파생확장) | 3 | `useLsFuturesTimeTrade`, `useLsFuturesMinute`, `useLsOptionSensitivityChart` |

---

## Key Components

### Trading UI (`components/trading/` -- 14 components)
- **OrderEntryForm**: 주문 유형 선택, 수량 퀵버튼, 틱 사이즈 자동보정, SL/TP, 잔고 검증
- **OrderBookWidget**: 호가 시각화 (Bid/Ask Ladder), 스프레드, 잔량 바차트
- **PositionsTable**: 실시간 수익률, 조건부 포매팅 (녹색/빨간색)
- **OneClickTradingPanel**: 원클릭 매수/매도
- **TradingModeToggle**: Paper/Live 전환 (확인 대화상자, Redis 동기화)
- **StockSymbolCombobox**: 종목 코드/이름 검색 콤보박스
- **FundamentalsPanel**: 재무제표 패널
- **QuickOrderBar**: 빠른 주문 바
- **LsTerminalEnhanced**: LS 터미널 심화 (시세/호가/체결/차트 LS 연동)
- **LsDataPanel**: LS 실시간 데이터 패널
- **BondsTradingPanel**: 채권 시세/잔고/매매/호가/차트/발행정보
- **OverseasTradingPanel**: 해외주식 LS 시세/차트 통합
- **DerivativesTradingPanel**: 파생상품 LS 매트릭스/Greeks/OI/투자자
- **HotStocksPanel** ★NEW: AI 추천 Top30 + 보유포지션 통합 핫종목 패널 (필터: 전체/보유/추천, 컴팩트 모드, 클릭→종목선택). 6개 메인 페이지에 사이드바/탭으로 통합

> ※ 기존 보조분석 Supplementary 컴포넌트 4개(Terminal/Overseas/Derivatives/OverseasFutures)는 mega-tab 서브탭으로 통합됨

### Intelligence Components (`components/intelligence/` -- 21 components)

#### Tabs (7) — v3.17: 5개 서브탭으로 재구성 (컴포넌트는 동일 유지)
- **NewsTab**: 뉴스 멀티소스 + 감성분석 + 종목 연동 → `뉴스·공시` 탭
- **ScannerTab**: 종목 스크리닝 → `스캐너` 탭
- **AIAnalysisTab**: AI 분석 (LLM) + 분석 히스토리 → `AI종합분석` 탭
- **BriefingTab**: 일일 AI 마켓 브리핑 → `브리핑` 탭
- **CalendarTab**: 경제 캘린더 → `뉴스·공시` 탭에 통합
- **OpportunitiesTab**: AI 투자 기회 → `추천&예측` 탭에 통합
- **ConsensusTab**: 컨센서스 분석 → `AI종합분석` 탭에 통합

#### Widgets (14)
- **MarketHeatmapTab**: 시장 히트맵
- **IntelligenceDashboard**: AI 요약 대시보드 (시장지수/브리핑/TOP3추천/핵심뉴스)
- **SentimentTrendChart**: recharts 기반 72시간 감성 트렌드 (hover 툴팁/반응형) ★v3.12 recharts 고도화
- **WatchlistAISummary**: 워치리스트 종목 AI 예측 점수 요약
- **SignalRadarChart**: 앙상블 6축 레이더 차트 (ML/시계열/이상치/기술적/수급/감성)
- **StockComparisonView**: 종목간 AI 점수 비교 (최대 3종목)
- **ForecastChart** ★NEW v3.12: AI 가격 예측 차트 (usePredictionForecast, 신뢰구간 밴드)
- **AnomalyAlertPanel** ★NEW v3.12: 이상 탐지 알림 패널 (심각도 컬러코딩, 감성 아이콘)
- **CandlestickMiniChart** ★NEW v3.12: 미니 캔들스틱 차트 (useStockHistory, 30일 OHLC)
- **InstitutionalFlowChart** ★NEW v3.12: 수급 동향 시각화 (기관/외인/개인 순매수 바 차트)
- **MultiTimeframePanel** ★NEW v3.12: 멀티 타임프레임 신호 비교 (5분/15분/1시간/일/주)
- **OrderBookDepth** ★NEW v3.12: 호가창 매수/매도 깊이 시각화 (10단계 + 비율)
- **DisclosureTimeline** ★NEW v3.12: 공시/기업이벤트 타임라인 (배당/분할/공시/실적)
- **VolatilityBand** ★NEW v3.12: 변동성 분석 위젯 (연간변동성/표준편차/가격범위)
- **ESSentimentTrendWidget** ★NEW v3.18: ES 감성 추세 Area 차트 (positive/negative/neutral, recharts)
- **JournalSearchWidget** ★NEW v3.18: 매매일지 ES 전문 검색 (하이라이팅)
- **ESAnomalyAlertsWidget** ★NEW v3.18: ML 이상 탐지 결과 (심각도 그리드 + 목록)
- **MarketStatsWidget** ★NEW v3.18: 종목별 시장 통계 (평균가/변동성/거래량)

> ※ v3.17: 인텔리전스 2 mega-tab × 5 서브탭 구조. /recommendations, /prediction 독립 라우트도 유지되며 intelligence `추천&예측` 탭에 lazy-load 통합.

### System Components (`components/system/` -- 2 components) ★NEW v3.18

| Component | Description |
|-----------|-------------|
| **LogViewerWidget** | ELK 로그 뷰어 (서비스/레벨/시간 필터, 실시간 갱신, traceback 펼침, 30s 폴링) |
| **KibanaPanel** | Kibana 대시보드 임베딩 (시스템 헬스/트레이딩/ML 대시보드 카드 + iframe) |

> Settings → 연동 탭에서 "시스템 로그", "Kibana" 서브탭으로 접근

### Charts (`components/charts/`)
- **candlestick-chart**: Lightweight Charts wrapper (캔들스틱 + 볼륨 + 지표 오버레이)
- **BacktestChart**: 백테스트 결과 시각화

### Market (`components/market/` -- 5 components)
- **LsMarketPanel**: LS 순위/테마/업종/섹터 통합 분석
- **LsConditionSearchPanel**: LS 조건검색 패널
- **ShortSellCreditPanel**: 공매도/신용 분석
- **EtfElwPanel**: ETF/ELW LS 종합분석 (ETF NAV/추적오차, ELW 검색/거래량)
- **WsTypesPanel**: KIS WebSocket 구독 유형 탐색기 (7카테고리, 60종 구독 유형 표시)

> ※ MarketSupplementary, ElwSupplementary, EtfSupplementary는 mega-tab 서브탭으로 통합됨

### Recommendations (`components/recommendations/` -- 2 components)
- **RecommendationDetailPanels**: 추천 상세 (기업정보/공매도/신용잔고)

> ※ RecommendationsSupplementary는 mega-tab 서브탭으로 통합됨

### Portfolio (`components/portfolio/` -- 6 components)
- **PortfolioHoldingsContent**: 보유종목 테이블 (KIS 연결 상태를 kisMode 기반으로 3단계 구분 표시: 연결/불안정/미설정, WS는 폐장 시 별도 표시)
- **PortfolioHeatmap**: 포트폴리오 히트맵
- **CorrelationMatrixPanel**: 상관관계 매트릭스
- **RiskDashboard**: 리스크 매트릭 (VaR, Sharpe, MDD)
- **PortfolioRiskEnhanced**: 심화 리스크 분석 (Monte Carlo, Stress Test)
- **DividendTab**: 배당금 분석

> ※ PortfolioSupplementary는 mega-tab 서브탭으로 통합됨

### Strategy (`components/strategy/` -- 8 components)
- **strategy-card**: 전략 카드 UI
- **backtest-dashboard** / **BacktestReport**: 백테스트 실행/결과
- **OptimizationHeatmap**: 파라미터 최적화 히트맵
- **AlgoExecutionPanel**: TWAP/VWAP/Iceberg 실행 + 예상거래량
- **PositionSizingPanel**: Kelly Criterion 포지션 사이징
- **StrategyComparison**: 전략 비교 분석
- **bot-status-monitor**: 봇 상태 모니터
- **live-logs**: 실시간 로그 뷰어

> ※ StrategySupplementary는 mega-tab 서브탭으로 통합됨

### Dashboard Widgets (`components/dashboard/` -- 10 components)
- **dashboard-widget-grid**: 대시보드 위젯 그리드 레이아웃
- **CrawlerStatus**: 크롤러 서비스 상태 (healthcheck 기반)
- **favorites-widget**: 관심종목 위젯
- **MarketOverview**: KOSPI, KOSDAQ 지수
- **TopMovers**: 상승/하락 종목 (이름 > 코드 표시)
- **stat-card**: 통계 카드 컴포넌트
- **sparkline-chart**: 스파크라인 차트
- **quick-actions**: 빠른 주문, 백테스트, 뉴스
- **portfolio-heatmap**: 포트폴리오 히트맵 위젯
- **onboarding-guide**: 온보딩 가이드

---

## Performance Optimizations

| Technique | Where |
|-----------|-------|
| Code Splitting | `dynamic()` + `React.lazy()` (차트, 테이블) |
| Virtual Scrolling | `@tanstack/react-virtual` (1000+ 종목 리스트) |
| Memoization | `React.memo()`, `useMemo()` (StockCard 등) |
| Debouncing | Input 300ms (과도한 API 호출 방지) |
| Throttling | WebSocket 메시지 (max 60 updates/s) |
| Prefetching | `onMouseEnter` -> `queryClient.prefetchQuery()` |
| Image Optimization | Next.js `Image` (lazy loading, priority) |
| SSR | Server Components (초기 로드 최적화) |

---

## Error Handling

- **ErrorBoundary**: React 에러 포착 -> fallback UI
- **Axios Interceptor**: 401 -> 자동 토큰 갱신 -> 실패 시 `/login` 리다이렉트
- **Toast**: `sonner` 라이브러리 (success/error/loading 패턴)

---

## Build & Deployment

```bash
npm run dev          # 개발 서버 (:3000)
npm run build        # 프로덕션 빌드 (standalone output)
npm run type-check   # tsc --noEmit
npm test             # Jest watch
npm run test:ci      # CI + coverage
```

### Environment Variables
```env
NEXT_PUBLIC_API_URL=http://localhost:28001
NEXT_PUBLIC_WS_URL=ws://localhost:28001
NEXT_PUBLIC_ENVIRONMENT=production
```

---

## UI/UX Design System

### Unified Page Layouts
모든 페이지는 통일된 레이아웃 표준을 따름:
- **헤더**: `h1 text-xl sm:text-2xl font-bold tracking-tight` + `h-5 w-5 sm:h-6 sm:w-6` 아이콘
- **메인 padding**: `app-layout`에서 `px-2 pt-[4.5rem] pb-20 sm:px-4 md:px-6 lg:px-8` 제공 -- 개별 페이지에서 padding 추가 금지
- **탭**: 2-tier 구조 — mega-tab 그룹 버튼(Row 1) + 서브탭 TabsTrigger(Row 2), `overflow-x-auto scrollbar-thin` + `shrink-0` (모바일 스크롤)
- **페이지 전환**: `animate-in fade-in slide-in-from-bottom-4 duration-500` 애니메이션
- **모바일 그리드**: `grid-cols-2` (stat cards), 반응형 breakpoints

### Terminal + Market Integration
- **터미널 페이지**: 주문, 차트, 포지션, 시장 개요를 하나의 페이지에서 통합
- **시장 탭**: 터미널 하단 패널에 "시장" 탭으로 지수/상승/하락/거래량/거래대금 종목 표시
- **AI추천 탭**: 터미널 하단 패널에 "AI추천" 탭으로 크롤러 추천 30종목을 AI 점수 순위별로 표시 (클릭 시 차트 종목 변경)
- **차트 타임프레임**: 일/주/월 선택기 (D/W/M) -- 지표 도구모음에 위치
- **종목 연동**: Market 페이지에서 종목 클릭 시 -> trading-store에 symbol 저장 -> `/terminal` 이동
- **차트 빈 상태**: BarChart3 아이콘 + 상태 메시지 (데이터 없음 / 종목 선택 필요)

---

## Stock Name UX

모든 종목 표시 UI에서 **종목명을 기본 표시**하도록 통일:
- `StockSymbolCombobox`: 종목명(코드) 형식으로 표시
- `command-palette`: 검색 결과에 종목명 우선 표시
- `dashboard/page.tsx`: Top Movers 종목명 표시
- `terminal/page.tsx`: 터미널 헤더 종목명 표시
- `candlestick-chart.tsx`: 차트 제목 종목명 표시
- `OrderEntryForm.tsx`: 주문 종목명 표시
- `OneClickTradingPanel.tsx`: 원클릭 패널 종목명 표시
- `AITradeExplainerModal.tsx`: AI 설명 모달 종목명 표시

---

## 2-Tier Tab Navigation (Mega-Tab 구조)

v3.10.0부터 모든 주요 페이지의 탭이 **mega-tab 그룹 + 서브탭** 2계층 구조로 통합됨.
기존 Supplementary(보조분석) 컴포넌트는 제거되고, 해당 기능이 각 페이지의 mega-tab 서브탭으로 흡수됨.

### 탭 구조 요약

| Page | Mega-Tab Groups | Sub-Tabs (total) | Notes |
|------|----------------|-------------------|-------|
| `/terminal` | Flat 14 탭 (mega-tab 미사용) | 14 | 포지션·주문, 시장(상승/하락/거래량/거래대금), 재무, 투자자, KIS데이터, 호가, 시간외, 해외, 파생, 채권, LS터미널, LS데이터, AI추천, **핫종목** |
| `/market` | 4 (시장·업종, 순위·랭킹, 수급·동향, 검색·특화) | ~13 | ELW/ETF/Market 보조분석 제거, WS유형 탭 추가 |
| `/portfolio` | 3 (종합잔고, 손익·성과, 권리·배당) | ~9 | Portfolio 보조분석 제거 |
| `/intelligence` | 2 (시장·뉴스, AI·분석) | 3 (브리핑, 뉴스·공시, AI분석) | v3.17: 3→2 mega-tab, 9→3 서브탭 단순화. AI·분석은 서브탭 없이 단일 통합 페이지 (AI분석+컨센서스+추천+예측+스캐너+위젯) |
| `/strategy` | 2 (전략연구소, 트레이딩봇) | ~4 | Strategy 보조분석 제거 |

### UI 패턴
- **Row 1**: `<Button variant="outline">` 메가탭 그룹 버튼 (pill 스타일) + 알림 배지 (v3.11)
- **Row 2**: `<TabsTrigger>` 서브탭 (활성 그룹 내 탭만 표시)
- `activeTab` state는 서브탭 값을 저장 → 메가탭은 파생 계산
- 기존 쿼리 파라미터 URL (`?tab=flow`) 호환 유지
- Intelligence 검색: 액션 버튼 4종 (AI분석/뉴스/예측/컨센서스) (v3.11)
- AI 분석 히스토리: localStorage 기반 최근 15종목 칩 리스트 (v3.11)

### 흡수된 페이지
- `/recommendations` → `/intelligence` "추천/예측" 메가탭에서 lazy-load (`dynamic()`)
- `/prediction` → `/intelligence` "추천/예측" 메가탭에서 lazy-load (`dynamic()`)
- 독립 라우트(`/recommendations`, `/prediction`)는 여전히 접근 가능

> 기존 Supplementary 컴포넌트(11종)의 KIS/LS hooks는 각 서브탭 컴포넌트에서 직접 호출하는 방식으로 전환.

---

## Known Limitations

1. **i18n**: 한국어/영어 혼용 (부분적 i18n 지원)
2. **PWA**: Service Worker 미적용
3. **Strategy Optimization UI**: 일부 미완성

---

*Frontend ↔ Backend API 연동 세부사항은 [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) 참조.*
