# API Reference -- KIS Trading Platform

**Version**: 3.18.0 | **Updated**: 2026-05-20  
**Total**: 686 endpoints (Backend 218 REST + KIS 296 + LS 142 + 5 WebSocket + Crawler 13 + TradingBot 12) | **Routers**: 47 (33 main + 8 market + 6 KIS extended) | **Base URL**: `/api/v1`

> Swagger UI: `http://localhost:28001/docs`
> 기본 계정: `admin/admin123`, `trader/trader123`
> **프론트엔드 연동**: KIS 154 hooks + LS 135 hooks = 289 React Query hooks로 전체 API 활용 (상세: [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md))
> **이 문서가 엔드포인트 수/라우터 수의 SSOT(Single Source of Truth)입니다.** 다른 문서의 수치는 이 문서 기준으로 갱신하세요.
> KIS/LS 원본 API 명세: [KIS OpenAPI 공식 문서](https://apiportal.koreainvestment.com/)

---

## Authentication (12 endpoints)

**Prefix**: `/auth`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/auth/token` | - | OAuth2 토큰 발급 |
| POST | `/auth/login` | - | 로그인 -> `TokenWithRefresh` |
| POST | `/auth/register` | - | 회원가입 |
| POST | `/auth/refresh` | - | 토큰 갱신 |
| GET | `/auth/me` | JWT | 현재 사용자 정보 |
| POST | `/auth/logout` | JWT | 로그아웃 (토큰 폐기) |
| POST | `/auth/logout/all` | JWT | 전체 세션 무효화 |
| POST | `/auth/change-password` | JWT | 비밀번호 변경 |
| POST | `/auth/forgot-password` | - | 비밀번호 재설정 요청 |
| POST | `/auth/reset-password` | - | 비밀번호 재설정 |
| POST | `/auth/verify-email` | - | 이메일 인증 |
| POST | `/auth/resend-verification` | - | 이메일 인증 재발송 |

---

## Account (3 endpoints)

**Prefix**: `/account`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/account/sync` | JWT | KIS 계좌 동기화 (reserved_cash 보존) |
| GET | `/account/{account_number}/balance` | JWT | 계좌 잔고 조회 |
| GET | `/account/{account_number}/positions` | JWT | 포지션 목록 조회 |

---

## Trading (12 endpoints)

**Prefix**: `/trading`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/trading/orders` | JWT | 주문 생성 (`Idempotency-Key` 헤더 필수) |
| POST | `/trading/orders/validate` | JWT | 주문 사전 검증 |
| GET | `/trading/orders` | JWT | 주문 목록 조회 (필터) |
| GET | `/trading/orders/{order_id}` | JWT | 주문 상세 조회 |
| GET | `/trading/orders/{order_id}/fills` | JWT | 주문 체결(fill) 내역 조회 (체결 수량, 가격, 수수료) |
| PATCH | `/trading/orders/{order_id}` | JWT | 주문 수정 |
| DELETE | `/trading/orders/{order_id}` | JWT | 주문 취소 |
| POST | `/trading/rebalance` | JWT | 리밸런싱 실행 |
| GET | `/trading/journal` | JWT | 매매일지 목록 조회 |
| POST | `/trading/journal` | JWT | 매매일지 생성 |
| PATCH | `/trading/journal/{entry_id}` | JWT | 매매일지 수정 |
| DELETE | `/trading/journal/{entry_id}` | JWT | 매매일지 삭제 |

**주문 파이프라인**: market hours -> circuit breaker -> account check -> price deviation -> KIS broker -> DB persist + outbox event (atomic) -> WebSocket broadcast

---

## Trading Calculator (3 endpoints)

**Prefix**: `/trading/calculator`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/trading/calculator/fees` | JWT (READ) | 수수료 계산 |
| POST | `/trading/calculator/profit-loss` | JWT (READ) | 손익 계산 |
| GET | `/trading/calculator/fee-schedule` | JWT (READ) | 수수료 체계 조회 |

---

## Market Data (3 endpoints)

**Prefix**: `/market-data` | **Auth**: Router-level `RequireRead()` -- 모든 엔드포인트 JWT 필수

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market-data/quotes` | JWT (READ) | 실시간 시세 조회 |
| GET | `/market-data/quote/{symbol}` | JWT (READ) | 종목별 시세 |
| POST | `/market-data/historical` | JWT (READ) | 히스토리컬 OHLCV (KIS API 우선 -> Naver Finance 폴백 -> DB 폴백, 성공 시 DB UPSERT 캐싱) |

> **OHLCV Sync**: Crawler가 Naver Finance 폴백으로 일봉 10년 / 주봉 10년 / 월봉 20년 데이터 자동 수집. KIS API 불가 시에도 전체 타임프레임 데이터 보장.

---

## Stocks (12 endpoints)

**Prefix**: `/stocks` | **Auth**: Router-level `RequireRead()` -- 모든 엔드포인트 JWT 필수 | **Architecture**: Clean Architecture (Domain Entity -> StockService -> IStockQueryRepository)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/stocks/summary` | JWT (READ) | 종목 요약 목록 (필수 쿼리: `symbols`) |
| GET | `/stocks/search` | JWT (READ) | 종목 검색 (필수 쿼리: `query`) |
| GET | `/stocks/{symbol}/quote` | JWT (READ) | 종목 상세 시세 |
| GET | `/stocks/{symbol}/financials` | JWT (READ) | 재무제표 |
| GET | `/stocks/{symbol}/indicators` | JWT (READ) | 기술적 지표 |
| GET | `/stocks/{symbol}/earnings-summary` | JWT (READ) | AI 실적 요약 |
| GET | `/stocks/{symbol}/corporate-actions` | JWT (READ) | 배당/분할/유상증자 이력 (쿼리: `action_type`, `limit`) |
| GET | `/stocks/{symbol}/disclosures` | JWT (READ) | DART 공시 목록 (corpCode.xml ZIP 매핑 기반, corp_code 존재 종목만 수집 — ETF/ETN/SPAC 등 미대상 자동 필터링) |
| GET | `/stocks/{symbol}/sentiment` | JWT (READ) | 종목별 뉴스 감성 분석 결과 조회 |
| GET | `/stocks/{symbol}/news` | JWT (READ) | 종목별 뉴스 기사 목록 조회 |
| GET | `/stocks/mappings/search` | JWT (READ) | 종목 코드 매핑 검색 |
| GET | `/stocks/mappings/{standard_code}` | JWT (READ) | 종목 코드 매핑 상세 |

---

## Prediction (4 endpoints)

**Prefix**: `/prediction` | **Auth**: Router-level `RequireRead()` -- 모든 엔드포인트 JWT 필수

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/prediction/score/{symbol}` | JWT (READ) | 종목 종합 AI 스코어 (ML 예측, 시계열, 이상 탐지, 기술지표, 수급, 감성 6개 시그널 통합) |
| POST | `/prediction/score/batch` | JWT (READ) | 일괄 종합 AI 스코어 조회 (최대 50개 종목) |
| GET | `/prediction/forecast/{symbol}` | JWT (READ) | 시계열 주가 예측 (Prophet/ARIMA, 1~30 거래일) |
| GET | `/prediction/anomalies/{symbol}` | JWT (READ) | 뉴스/감성 이상 탐지 (뉴스 볼륨, 감성 급변, 키워드 이벤트) |

**6개 시그널 앙상블**: ML 방향 예측 (Kronos-mini 가격예측) + 시계열 추세 (Prophet/ARIMA, 연간 계절성 자동 판단, ±30% CI 클램핑) + 이상 탐지 (뉴스 볼륨/감성 급변) + 기술지표 (RSI, MACD, MA Cross) + 수급 (거래량 분석) + 감성 분석 (FinBERT)

> **v3.16**: ML 시그널을 Kronos-mini(금융 K-line 기반 Foundation Model)로 교체. Prophet 최소 데이터 요구량 120→50으로 하향. 연간 계절성 데이터 기간 자동 판단(300일 미만 비활성화). 예측값 ±50% 초과 시 EMA fallback. `/prediction` 페이지에 30일 예측 차트(AreaChart) 추가.

> **v3.15**: DB 캐시 우선 조회 + 실시간 계산 fallback. `market_data` 테이블 기반 OHLCV. 예측값 클램핑(±30% 수익률, 가격 70~130%). `SIGNAL_DIVERGENCE` 경고 임계값 보정.

---

## Strategies (18 endpoints)

**Prefix**: `/strategies`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/strategies/schemas` | JWT | 전체 전략 파라미터 스키마 목록 (6종 전략 타입별 파라미터 정의) |
| GET | `/strategies/schemas/{strategy_type}` | JWT | 특정 전략 파라미터 스키마 조회 |
| POST | `/strategies` | JWT | 전략 생성 |
| GET | `/strategies` | JWT | 전략 목록 |
| GET | `/strategies/{strategy_id}` | JWT | 전략 상세 |
| PUT | `/strategies/{strategy_id}` | JWT | 전략 수정 |
| DELETE | `/strategies/{strategy_id}` | JWT | 전략 삭제 |
| POST | `/strategies/{strategy_id}/start` | JWT | 전략 실행 |
| POST | `/strategies/{strategy_id}/pause` | JWT | 전략 일시정지 |
| POST | `/strategies/{strategy_id}/stop` | JWT | 전략 중지 |
| GET | `/strategies/{strategy_id}/performance` | JWT | 전략 성과 |
| POST | `/strategies/{strategy_id}/backtest` | JWT | 전략별 백테스트 |
| POST | `/strategies/backtest` | JWT | Ad-hoc 백테스트 |
| GET | `/strategies/backtest/results` | JWT | 백테스트 결과 목록 |
| GET | `/strategies/backtest/{backtest_id}` | JWT | 백테스트 결과 상세 |
| POST | `/strategies/optimize` | JWT | 파라미터 최적화 |
| GET | `/strategies/optimize/{task_id}/status` | JWT | 최적화 상태 |
| DELETE | `/strategies/optimize/{task_id}` | JWT | 최적화 취소 |

> **전략 스키마 레지스트리**: `GET /strategies/schemas`로 7종 전략(bs_custom, ma_cross, rsi_bollinger, vwap, atr_trailing, twap, meta_strategy)의 파라미터 정의(이름, 타입, 기본값, min/max, 설명, 그룹)를 반환. 프론트엔드 전략 설정 모달이 이 스키마를 기반으로 동적 폼을 렌더링. **meta_strategy**는 시장 국면(상승/횡보/하락) 자동 판별 기반 서브전략 동적 활성화 메타 전략.

---

## AI & LLM (16 endpoints)

**Prefix**: `/ai` | **Auth**: Router-level `RequireRead()` -- 모든 엔드포인트 JWT 필수

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/ai/insights` | JWT (READ) | AI 마켓 인사이트 |
| POST | `/ai/recommend` | JWT (READ) | 종목 추천 |
| GET | `/ai/analyze/{symbol}` | JWT (READ) | 종목 AI 분석 |
| POST | `/ai/news/sentiment` | JWT (READ) | 뉴스 감성분석 |
| GET | `/ai/news/latest` | JWT (READ) | 최신 뉴스 |
| GET | `/ai/news/trending` | JWT (READ) | 트렌딩 토픽 |
| POST | `/ai/extract-entities` | JWT (READ) | 개체명 추출 (NER) |
| GET | `/ai/trades/{order_id}/explain` | JWT (READ) | 매매 AI 설명 |
| GET | `/ai/opportunities` | JWT (READ) | AI 투자 기회 |
| GET | `/ai/crawler-recommendations` | JWT (READ) | 크롤러 기반 일일 추천 종목 |
| GET | `/ai/sentiment/history` | JWT (READ) | 감성 히스토리 |
| GET | `/ai/health` | JWT (READ) | AI 서비스 상태 |
| GET | `/ai/briefing` | JWT (READ) | 일일 AI 마켓 브리핑 |
| GET | `/ai/models` | JWT (READ) | 사용 가능한 LLM 모델 목록 |
| GET | `/ai/models/current` | JWT (READ) | 현재 활성 LLM 모델 조회 |
| PUT | `/ai/models/current` | JWT (READ) | 활성 LLM 모델 변경 |

---

## Market Analysis (33 endpoints)

**Prefix**: `/market`

### Overview (13) -- 6 Public + 7 KIS 캐시
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/overview` | - | 시장 개요 |
| GET | `/market/indices` | - | 주요 지수 |
| GET | `/market/gainers` | - | 상승 종목 |
| GET | `/market/losers` | - | 하락 종목 |
| GET | `/market/active` | - | 거래 활발 종목 |
| GET | `/market/sentiment` | - | 시장 센티먼트 |
| GET | `/market/kis/rankings` | - | KIS 캐시 랭킹 데이터 |
| GET | `/market/kis/investor` | - | KIS 캐시 투자자/프로그램 데이터 |
| GET | `/market/kis/market-info` | - | KIS 캐시 지수/시장 정보 |
| GET | `/market/kis/gainers` | - | KIS 실시간 상승종목 |
| GET | `/market/kis/losers` | - | KIS 실시간 하락종목 |
| GET | `/market/kis/active` | - | KIS 실시간 거래활발 |
| GET | `/market/kis/market-cap` | - | KIS 시가총액 상위 |

### Sectors (2) -- JWT (READ) 필수
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/sectors/performance` | JWT (READ) | 섹터 성과 |
| GET | `/market/sectors/rotation` | JWT (READ) | 섹터 로테이션 |

### Volatility (4) -- JWT (READ) 필수
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/volatility/{symbol}` | JWT (READ) | 종목 변동성 |
| POST | `/market/volatility` | JWT (READ) | 변동성 분석 |
| GET | `/market/volatility/{symbol}/percentile` | JWT (READ) | 변동성 백분위 |
| POST | `/market/volatility/compare` | JWT (READ) | 변동성 비교 |

### Analysis (5) -- JWT (READ) 필수
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/heatmap` | JWT (READ) | 히트맵 |
| GET | `/market/correlation-matrix` | JWT (READ) | 상관관계 매트릭스 (필수 쿼리: `symbols`) |
| GET | `/market/institutional-flow` | JWT (READ) | 기관 수급 |
| POST | `/market/scanner` | JWT (READ) | 스캐너 |
| POST | `/market/cointegration` | JWT (READ) | 공적분 검정 |

### Yield Curve (2) -- JWT (READ) 필수
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/yield-curve` | JWT (READ) | 수익률 곡선 |
| GET | `/market/yield-curve/historical-spread` | JWT (READ) | 금리 스프레드 |

### Status & Macro (4)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/status` | - | 시장 상태 (Public) |
| POST | `/market/multi-timeframe` | JWT (READ) | 멀티 타임프레임 |
| GET | `/market/calendar` | JWT (READ) | 경제 캘린더 |
| GET | `/market/orderbook/{symbol}` | JWT (READ) | 호가 |

### Sentiment (3) -- JWT (READ) 필수
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/market/sentiment/summary/{symbol}` | JWT (READ) | 종목 감성 분석 요약 |
| GET | `/market/sentiment/recent/{symbol}` | JWT (READ) | 최근 감성 분석 기록 |
| GET | `/market/sentiment/timeseries/{symbol}` | JWT (READ) | 감성 분석 시계열 |

---

## Price Alerts (7 endpoints)

**Prefix**: `/alerts` | **Architecture**: Clean Architecture

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/alerts` | JWT (READ) | 알림 목록 |
| POST | `/alerts` | JWT (TRADE) | 알림 생성 |
| GET | `/alerts/summary` | JWT (READ) | 알림 요약 (total, active, triggered) |
| GET | `/alerts/{alert_id}` | JWT (READ) | 알림 상세 |
| PUT | `/alerts/{alert_id}` | JWT (TRADE) | 알림 수정 |
| DELETE | `/alerts/{alert_id}` | JWT (TRADE) | 알림 삭제 |
| POST | `/alerts/{alert_id}/deactivate` | JWT (TRADE) | 알림 비활성화 |

**조건**: `ABOVE | BELOW | PERCENT_UP | PERCENT_DOWN` -- PERCENT 조건은 `(Δ/reference_price)×100 ≥ target%`

---

## Watchlist (8 endpoints)

**Prefix**: `/watchlist` | **Storage**: Redis (TTL 1년)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/watchlist` | JWT (READ) | 기본 관심목록 |
| POST | `/watchlist` | JWT (TRADE) | 심볼 추가 |
| DELETE | `/watchlist/{symbol}` | JWT (TRADE) | 심볼 제거 |
| GET | `/watchlist/lists` | JWT (READ) | 그룹 목록 |
| POST | `/watchlist/lists` | JWT (TRADE) | 그룹 생성 |
| DELETE | `/watchlist/lists/{list_id}` | JWT (TRADE) | 그룹 삭제 |
| POST | `/watchlist/lists/{list_id}/symbols` | JWT (TRADE) | 그룹에 심볼 추가 |
| DELETE | `/watchlist/lists/{list_id}/symbols/{symbol}` | JWT (TRADE) | 그룹에서 심볼 제거 |

**Limits**: 20 watchlists/user, 100 symbols/list

---

## Notes & Journal (7 endpoints)

**Prefix**: `/notes` | **Storage**: PostgreSQL

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/notes` | JWT (READ) | 노트 목록 (페이지네이션) |
| POST | `/notes` | JWT (TRADE) | 노트 생성 |
| GET | `/notes/summary` | JWT (READ) | 노트 요약 |
| GET | `/notes/{note_id}` | JWT (READ) | 노트 상세 |
| PUT | `/notes/{note_id}` | JWT (TRADE) | 노트 수정 |
| DELETE | `/notes/{note_id}` | JWT (TRADE) | 노트 삭제 |
| POST | `/notes/{note_id}/pin` | JWT (TRADE) | 노트 고정 |

**Types**: stock, chart, order, trade, idea, research, alert, other | **Limits**: 500 notes/user

---

## Portfolio (3 endpoints)

**Prefix**: `/portfolio`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/portfolio` | JWT (READ) | 포트폴리오 요약 (totalValue, P&L, positions) |
| GET | `/portfolio/risk` | JWT (READ) | 리스크 메트릭 (VaR, Sharpe, Sortino, Beta, MDD) |
| GET | `/portfolio/trades/markers` | JWT (READ) | 트레이드 마커 (차트 오버레이) |

---

## Users (4 endpoints)

**Prefix**: `/users`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/users/profile` | JWT (READ) | 프로필 조회 |
| PUT | `/users/profile` | JWT (WRITE) | 프로필 수정 |
| GET | `/users/preferences` | JWT (READ) | 사용자 설정 조회 |
| PUT | `/users/preferences` | JWT (WRITE) | 사용자 설정 수정 |

---

## Reports (5 endpoints)

**Prefix**: `/reports`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/reports/pnl` | JWT (READ) | P&L 리포트 (DB 없으면 KIS 월별 청크 체결내역 폴백) |
| GET | `/reports/fees` | JWT (READ) | 수수료 리포트 (DB 없으면 KIS 체결내역에서 수수료 추출 폴백) |
| GET | `/reports/balance-history` | JWT (READ) | 잔고 변동 이력 |
| GET | `/reports/equity-curve` | JWT (READ) | 에쿠티 커브 |
| GET | `/reports/investment-pnl-calendar` | JWT (READ) | 투자 손익 캘린더 (FIFO 기반 거래별 상세, 일자별/월별/포트폴리오 요약) |

---

## Admin (21 endpoints)

**Prefix**: `/admin` | **Auth**: Admin 전용 | **Architecture**: Clean Architecture

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/admin/health` | 시스템 헬스 |
| GET | `/admin/system/info` | 시스템 정보 |
| POST | `/admin/cache/flush` | Redis 캐시 초기화 |
| POST | `/admin/config/update` | 설정 업데이트 |
| GET | `/admin/dlq/tasks` | DLQ 태스크 목록 |
| POST | `/admin/dlq/replay` | DLQ 재처리 |
| GET | `/admin/users` | 사용자 목록 (페이지네이션) |
| GET | `/admin/users/{user_id}` | 사용자 상세 |
| PUT | `/admin/users/{user_id}/role` | 역할 변경 |
| POST | `/admin/users/{user_id}/deactivate` | 사용자 비활성화 |
| POST | `/admin/es-sync` | Elasticsearch 동기화 트리거 |
| GET | `/admin/pipeline-runs` | 파이프라인 실행 로그 목록 조회 |
| GET | `/admin/recommendations/history` | 추천 종목 이력 조회 (날짜/종목 필터, 점수) |
| GET | `/admin/trade-explanations` | AI 생성 매매 설명 목록 조회 |
| GET | `/admin/earnings-summaries` | AI 생성 실적 요약 목록 조회 |
| GET | `/admin/yield-curves` | 금리 커브 이력 조회 (1M~30Y 만기별 금리) |
| GET | `/admin/yield-curves/latest` | 최신 금리 커브 단건 조회 |
| GET | `/admin/news-sentiment` | 뉴스 감성 분석 결과 목록 조회 (종목별 필터) |
| GET | `/admin/corporate-actions` | 기업 이벤트(배당, 분할 등) 목록 조회 |
| GET | `/admin/order-fills` | 주문 체결 내역 목록 조회 (주문 ID 필터) |
| GET | `/admin/news-articles` | 뉴스 기사 목록 조회 (종목/카테고리 필터) |

---

## System (10 endpoints)

**Prefix**: `/system`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/system/health` | - | 헬스체크 |
| GET | `/system/health/detailed` | JWT (READ) | 상세 헬스체크 |
| GET | `/system/version` | - | 버전 정보 |
| GET | `/system/connections` | JWT (READ) | 커넥션 상태 |
| GET | `/system/metrics/summary` | JWT (READ) | 메트릭 요약 |
| GET | `/system/logs/recent` | Admin | 최근 로그 |
| GET | `/system/alerts` | JWT (READ) | 시스템 알림 |
| POST | `/system/client-errors` | - | 프론트엔드 클라이언트 에러 리포트 |
| GET | `/system/notification-settings` | Admin | 알림 설정 조회 |
| POST | `/system/telegram-test` | Admin | Telegram 테스트 메시지 발송 |

---

## Circuit Breaker (9 endpoints)

**Prefix**: `/circuit-breaker`

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/circuit-breaker/status` | 전체 상태 |
| GET | `/circuit-breaker/status/{breaker_name}` | 개별 상태 |
| POST | `/circuit-breaker/reset/{breaker_name}` | 개별 리셋 |
| POST | `/circuit-breaker/reset-all` | 전체 리셋 |
| GET | `/circuit-breaker/health-check` | 헬스체크 |
| POST | `/circuit-breaker/{service_name}/force-open` | 강제 오픈 |
| GET | `/circuit-breaker/events` | 이벤트 로그 |
| GET | `/circuit-breaker/trading-lock` | TradingLock 상태 조회 (lock_active, reason, locked_at, ttl) |
| POST | `/circuit-breaker/trading-lock` | TradingLock 수동 잠금/해제 (action: lock/unlock, reason) |

---

## Search (7 endpoints)

**Prefix**: `/search` | **Auth**: JWT (READ) | **Backend**: Elasticsearch Nori Analyzer

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/search/news` | JWT (READ) | NLP 뉴스 검색 (Nori 형태소 분석, 감성/종목/날짜 필터, 하이라이팅) |
| GET | `/search/news/sentiment-trend` | JWT (READ) | 감성 추세 시계열 (positive/negative/neutral 집계) |
| GET | `/search/news/sentiment-spikes` | JWT (READ) | 감성 급변 종목 감지 |
| GET | `/search/journal` | JWT (READ) | 매매일지 전문 검색 (trigger_condition/notes Nori 분석) |
| GET | `/search/global` | JWT (READ) | 글로벌 통합 검색 (Cmd+K, 뉴스/일지/백테스트 동시) |
| GET | `/search/backtests` | JWT (READ) | 백테스트 결과 검색 (전략/기간/수익률 필터) |
| GET | `/search/market/stats` | JWT (READ) | 시장 통계 집계 (종목별 평균가/변동성/거래량) |

---

## Log Search (3 endpoints)

**Prefix**: `/search/logs` | **Auth**: JWT (READ) | **Backend**: Elasticsearch (Filebeat → ELK)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/search/logs` | JWT (READ) | 애플리케이션 로그 검색 (서비스/레벨/시간 필터, trace_id 연동) |
| GET | `/search/logs/stats` | JWT (READ) | 로그 레벨 분포 통계 (에러율, 서비스별 집계) |
| GET | `/search/logs/errors` | JWT (READ) | 에러 로그 그룹핑 요약 (메시지별 건수, 최근 발생시각) |

---

## Alerts — ML Anomaly Detection (3 endpoints)

**Prefix**: `/alerts` | **Auth**: JWT (READ) | **Backend**: Elasticsearch ML `.ml-anomalies-*`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/alerts/anomalies` | JWT (READ) | ML 이상 탐지 결과 조회 (에러율/레이턴시 스파이크) |
| GET | `/alerts/anomalies/stats` | JWT (READ) | 이상 탐지 요약 (심각도별 건수, 상위 서비스) |
| POST | `/alerts/acknowledge` | JWT | 알림 확인 처리 |

---

## Export (5 endpoints)

**Prefix**: `/export` | **Response**: CSV

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/export/orders` | 주문 내역 CSV |
| GET | `/export/trades` | 체결 내역 CSV |
| GET | `/export/positions` | 포지션 CSV |
| GET | `/export/portfolio` | 포트폴리오 CSV |
| GET | `/export/pnl` | P&L CSV |

---

## Dashboard (1 endpoint)

**Prefix**: `/dashboard`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/dashboard/summary` | JWT (READ) | 대시보드 요약 데이터 일괄 조회 (잔고, 포지션, 주문, 전략, 봇 상태, 승률 병렬 fetch) |

---

## Bot Control (13 endpoints)

**Prefix**: `/bot` | **Backend -> TradingBot 프록시**

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/bot/status` | READ | 봇 상태 조회 |
| GET | `/bot/mode` | READ | 트레이딩 모드 조회 (paper/live) |
| PUT | `/bot/mode` | TRADE | 모드 변경 (Redis 영속화) |
| POST | `/bot/start` | TRADE | 봇 시작 |
| POST | `/bot/stop` | TRADE | 봇 중지 |
| GET | `/bot/control/status` | READ | TradingBot 서비스 상세 상태 프록시 조회 (잔고, 에퀴티, 전략, 활성 포지션) |
| GET | `/bot/positions` | READ | 봇 포지션 조회 (프록시) |
| GET | `/bot/journal` | READ | 봇 매매저널 조회 (프록시) |
| GET | `/bot/risk/status` | READ | 봇 리스크 상태 조회 (프록시) |
| GET | `/bot/sentiment` | READ | 봇 센티먼트 캐시 조회 (프록시) |
| POST | `/bot/position-sizing/calculate` | TRADE | 포지션 사이징 계산 (프록시) |
| GET | `/bot/execution/algorithms` | READ | 알고 실행 엔진 목록 (프록시) |
| POST | `/bot/execution/simulate` | TRADE | 알고리즘 실행 시뮬레이션 (프록시) |

---

## WebSocket (5 channels + 1 REST)

**Prefix**: `/ws`

| Type | Endpoint | Auth | Events |
|------|----------|------|--------|
| WS | `/ws/market-data` | Optional | `price_update`, `orderbook` (Redis Pub/Sub, 전용 연결) |
| WS | `/ws/orders` | Required | `order_created`, `order_filled`, `order_cancelled`, `trade_executed` |
| WS | `/ws/positions` | Required | `position_opened`, `position_closed`, `balance_updated` |
| WS | `/ws/system-alerts` | Optional | `alert_triggered`, `signal_generated` |
| WS | `/ws/account` | Required | `balance_updated`, `account_synced`, `reserved_cash_changed` |
| GET | `/ws/connections` | - | 연결 상태 조회 |

### Subscribe (market-data)
```json
{"type": "subscribe", "symbols": ["005930", "000660"]}
```

### Replay (missed messages)
```json
{"type": "replay", "since_seq": 42}
```
> 서버는 `since_seq` 이후 놓친 메시지를 순서대로 재전송합니다 (ReplayBuffer per-room ring buffer).

### Outbox Event Pipeline
```
DB outbox_events (PENDING) -> OutboxEventDispatcher (2s poll)
  -> route_outbox_event() -> WebSocketManager.broadcast_to_room()
  -> Redis Pub/Sub -> connected clients
```

---

## Crawler Service (13 endpoints)

**Base URL**: `http://localhost:28002`

> **DART 크롤링 최적화**: corp_code 매핑이 존재하는 종목만 사전 필터링하여 크롤링. ETF, ETN, SPAC, 우선주 등 DART 미대상 종목은 자동 스킵. 네거티브 캐싱으로 매핑 실패 종목 재시도 방지. corpCode.xml ZIP 다운로드 실패 시 최대 3회 지수 백오프 재시도. 로그 레벨: 미대상 종목 스킵 → `debug`, 필터링 요약 → `info`.
>
> **KIS 잔고 스냅샷**: 6시간마다 `inquire_balance` → `balance_history` 테이블 기록. `KIS_MODE` 환경변수에 따라 실전/모의 서버 자동 선택. 대시보드 자산 추이(에쿼티 커브) 차트 데이터 소스.
>
> **OHLCV 데이터 범위**: 일봉 10년 / 주봉 10년 / 월봉 20년 (Naver Finance fallback 기준). KIS API 일봉 조회 시 최대 3회 재시도 (연결/타임아웃 오류).
>
> **News Vectorizer**: OpenAI 401 인증 실패 시 1시간 쿨다운 후 재시도 (warning 스팸 방지).
>
> **TimescaleDB 압축 유지보수**: 매일 1회 columnstore 변환 실패 청크를 decompress→recompress 순으로 자동 복구.

### Core (7 endpoints)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | 서비스 정보 |
| GET | `/health` | 서비스 상태 |
| GET | `/scheduler/status` | 스케줄러 상태 |
| POST | `/scheduler/tasks/{task_id}/trigger` | 수동 크롤링 트리거 |
| POST | `/pipeline/recommendations/run` | 추천 파이프라인 실행 |
| GET | `/pipeline/recommendations/latest` | 최신 추천 결과 조회 |
| GET | `/pipeline/runs` | 파이프라인 실행 이력 |

### News API (6 endpoints)

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/news/latest` | 뉴스 목록 |
| GET | `/api/news/trending` | 트렌딩 뉴스 |
| GET | `/api/news/search` | 뉴스 검색 |
| GET | `/api/news/health` | 뉴스 API 헬스체크 |
| GET | `/api/news/{news_id}` | 뉴스 상세 |
| POST | `/api/news/trigger` | 수동 뉴스 크롤링 |

---

## TradingBot Service (12 endpoints)

**Base URL**: `http://localhost:28003`

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | 봇 상태 (strategy, symbols, mode) |
| GET | `/` | 서비스 정보 |
| POST | `/control/start` | 봇 시작 (strategy, symbols, dry_run) |
| POST | `/control/stop` | 봇 중지 |
| GET | `/control/status` | 상세 상태 |
| GET | `/journal` | 매매 저널 (DB 영속화) |
| GET | `/positions` | 봇 포지션 |
| GET | `/sentiment` | 센티먼트 캐시 조회 |
| GET | `/risk/status` | 리스크 가드레일 상태 |
| POST | `/position-sizing/calculate` | Kelly Criterion 포지션 사이징 |
| GET | `/execution/algorithms` | 알고 실행 엔진 목록 (TWAP/VWAP/Iceberg/Smart) |
| POST | `/execution/simulate` | 알고리즘 실행 시뮬레이션 |

---

## Testing Examples

### cURL
```bash
# Login
TOKEN=$(curl -s -X POST http://localhost:28001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"trader","password":"trader123"}' | jq -r .access_token)

# Get quote
curl http://localhost:28001/api/v1/stocks/005930/quote -H "Authorization: Bearer $TOKEN"

# Place order (idempotency)
curl -X POST http://localhost:28001/api/v1/trading/orders \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: $(uuidgen)" \
  -H "Content-Type: application/json" \
  -d '{"symbol":"005930","side":"BUY","order_type":"LIMIT","quantity":10,"price":73000}'
```

---

## KIS OpenAPI Direct (49 endpoints)

**Prefix**: `/kis` | **Auth**: `RequireRead()` (시세) / `RequireTrade()` (계좌)

### 시세 (7 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/quote/{symbol}` | JWT (READ) | KIS 종목 현재가 |
| GET | `/kis/asking-price/{symbol}` | JWT (READ) | KIS 호가 (예상체결) |
| GET | `/kis/conclusion/{symbol}` | JWT (READ) | KIS 체결 데이터 |
| GET | `/kis/daily-price/{symbol}` | JWT (READ) | KIS 일별 시세 (D/W/M) |
| GET | `/kis/time-chart/{symbol}` | JWT (READ) | KIS 분봉 차트 |
| GET | `/kis/vi-status/{symbol}` | JWT (READ) | KIS VI 상태 조회 |
| GET | `/kis/overtime/{symbol}` | JWT (READ) | KIS 시간외 가격 |

### 순위 (5 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/ranking/fluctuation` | JWT (READ) | 등락률 순위 |
| GET | `/kis/ranking/volume` | JWT (READ) | 거래량 순위 |
| GET | `/kis/ranking/market-cap` | JWT (READ) | 시가총액 순위 |
| GET | `/kis/ranking/disparity` | JWT (READ) | 이격도 순위 |
| GET | `/kis/ranking/near-new-highlow` | JWT (READ) | 신고/신저가 근접 |

### 투자자/뉴스/의견 (5 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/investor/{symbol}` | JWT (READ) | 종목별 투자자 매매동향 |
| GET | `/kis/investor/foreign-institution` | JWT (READ) | 외국계 전체 매매동향 |
| GET | `/kis/member/{symbol}` | JWT (READ) | 종목별 회원사 매매동향 |
| GET | `/kis/news/{symbol}` | JWT (READ) | 종목 뉴스 |
| GET | `/kis/opinion/{symbol}` | JWT (READ) | 투자의견 |

### 재무 (4 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/financial/{symbol}/balance-sheet` | JWT (READ) | 대차대조표 |
| GET | `/kis/financial/{symbol}/income-statement` | JWT (READ) | 손익계산서 |
| GET | `/kis/financial/{symbol}/ratios` | JWT (READ) | 재무비율 (성장/수익/안정성) |
| GET | `/kis/financial/{symbol}/estimate` | JWT (READ) | 추정실적 |

### 기업이벤트/수급 (4 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/corporate/{symbol}/dividend` | JWT (READ) | 배당 정보 |
| GET | `/kis/corporate/{symbol}/all` | JWT (READ) | 기업이벤트 전체 |
| GET | `/kis/credit/{symbol}` | JWT (READ) | 신용잔고 |
| GET | `/kis/short-sale/{symbol}` | JWT (READ) | 공매도 데이터 |

### 계좌 (4 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/account/balance` | JWT (TRADE) | 잔고 조회 |
| GET | `/kis/account/orderable/{symbol}` | JWT (TRADE) | 매수가능수량 |
| GET | `/kis/account/sellable/{symbol}` | JWT (TRADE) | 매도가능수량 |
| GET | `/kis/account/period-profit` | JWT (TRADE) | 기간손익 |

### 지수 (2 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/index/{index_code}` | JWT (READ) | 지수 현재가 |
| GET | `/kis/index/{index_code}/daily` | JWT (READ) | 지수 일별 시세 |

### 해외주식 (3 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/overseas/quote/{exchange}/{symbol}` | JWT (READ) | 해외주식 현재가 |
| GET | `/kis/overseas/daily/{exchange}/{symbol}` | JWT (READ) | 해외주식 일별 시세 |
| GET | `/kis/overseas/balance` | JWT (TRADE) | 해외주식 잔고 |

### 채권 (3 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/bond/{bond_code}` | JWT (READ) | 채권 현재가 |
| GET | `/kis/bond/{bond_code}/daily` | JWT (READ) | 채권 일별 시세 |
| GET | `/kis/bond/search` | JWT (READ) | 채권 검색 |

### 선물/옵션 (2 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/futures/{symbol}` | JWT (READ) | 선물/옵션 현재가 |
| GET | `/kis/futures/{symbol}/daily` | JWT (READ) | 선물/옵션 일별 시세 |

### ELW (2 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/elw/{symbol}` | JWT (READ) | ELW 현재가 |
| GET | `/kis/elw/{symbol}/greeks` | JWT (READ) | ELW 그리스 지표 |

### ETF/ETN (3 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/etf/{symbol}` | JWT (READ) | ETF/ETN 현재가 |
| GET | `/kis/etf/{symbol}/nav` | JWT (READ) | ETF/ETN NAV |
| GET | `/kis/etf/{symbol}/components` | JWT (READ) | ETF 구성종목 |

### WebSocket 구독 유형 (1 endpoint)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/ws-types` | JWT (READ) | KIS WebSocket 구독 유형 전체 목록 (60 types, 7 categories) |

### 계좌 보충 (4 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/account/balance-full` | JWT (TRADE) | 잔고 조회 (전체 보유종목 + 계좌 요약) |
| GET | `/kis/account/summary` | JWT (TRADE) | 계좌 요약 (예수금, 총평가, 총손익) |
| GET | `/kis/account/ccnl` | JWT (TRADE) | 당일 체결내역 |
| GET | `/kis/account/daily-ccld` | JWT (TRADE) | 일별 주문체결 조회 |

---

## KIS 국내주식 확장 (109 endpoints)

**Prefix**: `/kis` | **Router**: `kis_domestic_extra.py` | **Auth**: `RequireRead()` / `RequireTrade()`

### 시세 확장 (9 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/quote-v2/{symbol}` | JWT (READ) | 종목 현재가 v2 |
| GET | `/kis/quote-balance/{symbol}` | JWT (READ) | 호가 잔량 |
| GET | `/kis/volume-power/{symbol}` | JWT (READ) | 체결강도 |
| GET | `/kis/daily-chart/{symbol}` | JWT (READ) | 일별 차트 |
| GET | `/kis/time-dailychart/{symbol}` | JWT (READ) | 분봉 일별 차트 |
| GET | `/kis/conclusion-time/{symbol}` | JWT (READ) | 시간별 체결 |
| GET | `/kis/daily-trade-volume/{symbol}` | JWT (READ) | 일별 거래량 상세 |
| GET | `/kis/elw-price/{symbol}` | JWT (READ) | ELW 현재가 (국내주식) |
| GET | `/kis/search-stock` | JWT (READ) | 종목 검색 |

### 시간외 (7 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/overtime-price/{symbol}` | JWT (READ) | 시간외 현재가 |
| GET | `/kis/overtime-asking/{symbol}` | JWT (READ) | 시간외 호가 |
| GET | `/kis/overtime-volume` | JWT (READ) | 시간외 거래량 순위 |
| GET | `/kis/overtime-conclusion/{symbol}` | JWT (READ) | 시간외 체결 |
| GET | `/kis/overtime-fluctuation` | JWT (READ) | 시간외 등락률 |
| GET | `/kis/overtime-exp-fluct` | JWT (READ) | 시간외 예상체결 등락 |
| GET | `/kis/after-hour-balance` | JWT (READ) | 시간외 잔량 순위 |

### 랭킹 확장 (14 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/ranking/fluctuation-detail` | JWT (READ) | 등락률 상세 |
| GET | `/kis/ranking/volume-surge` | JWT (READ) | 거래량 급증 순위 |
| GET | `/kis/ranking/new-highlow` | JWT (READ) | 신고저가 |
| GET | `/kis/ranking/bulk-trans` | JWT (READ) | 대량체결건수 |
| GET | `/kis/ranking/capture-uplow` | JWT (READ) | 상하한가 포착 |
| GET | `/kis/ranking/trade-volume` | JWT (READ) | 거래량 순위 |
| GET | `/kis/ranking/trade-by-amount` | JWT (READ) | 거래대금별 |
| GET | `/kis/ranking/trade-pbmn` | JWT (READ) | 거래대금 비중 |
| GET | `/kis/ranking/top-interest` | JWT (READ) | 관심종목 상위 |
| GET | `/kis/ranking/short-sale/{symbol}` | JWT (READ) | 공매도 현황 |
| GET | `/kis/ranking/pbar-tratio` | JWT (READ) | 가격대별 거래 비중 |
| GET | `/kis/ranking/prefer-disparity` | JWT (READ) | 우선주 괴리율 |
| GET | `/kis/ranking/profit-asset-index` | JWT (READ) | 수익자산 지수 |
| GET | `/kis/ranking/traded-by-company` | JWT (READ) | 증권사별 거래 |

> **v3.16 삭제**: `updown-rate`(등락비율), `quick-change`(급변), `trade-growth`(거래성장률), `trade-turnover`(회전율) — KIS API 미지원 스텁 제거

### 예상체결 (5 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/expected/closing/{symbol}` | JWT (READ) | 예상 종가 |
| GET | `/kis/expected/index-trend` | JWT (READ) | 예상 지수 추이 |
| GET | `/kis/expected/price-trend` | JWT (READ) | 예상 체결가 추이 |
| GET | `/kis/expected/total-index` | JWT (READ) | 예상 종합지수 |
| GET | `/kis/expected/trans-updown` | JWT (READ) | 예상 거래 등락 |

### 투자자/프로그램매매 확장 (15 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/investor/daily-by-market` | JWT (READ) | 시장별 일별 투자자 |
| GET | `/kis/investor/time-by-market` | JWT (READ) | 시장별 시간별 투자자 |
| GET | `/kis/investor/by-stock-daily/{symbol}` | JWT (READ) | 종목 투자자별 일별 |
| GET | `/kis/investor/trend-estimate/{symbol}` | JWT (READ) | 투자자 동향 추정 |
| GET | `/kis/member/daily/{symbol}` | JWT (READ) | 회원사 일별 매매 |
| GET | `/kis/foreign/pchs-trend` | JWT (READ) | 외국인 매수 추이 |
| GET | `/kis/foreign/trade-estimate` | JWT (READ) | 외국인 매매 추정 |
| GET | `/kis/foreign/trade-trend` | JWT (READ) | 외국인 매매 동향 |
| GET | `/kis/invest-opbysec/{symbol}` | JWT (READ) | 증권사별 투자의견 |
| GET | `/kis/hts-top-view` | JWT (READ) | HTS 인기 종목 |
| GET | `/kis/program/today` | JWT (READ) | 당일 프로그램매매 |
| GET | `/kis/program/daily` | JWT (READ) | 일별 프로그램매매 |
| GET | `/kis/program/investor-today` | JWT (READ) | 투자자별 프로그램매매 당일 |
| GET | `/kis/program/by-stock/{symbol}` | JWT (READ) | 종목별 프로그램매매 |
| GET | `/kis/program/by-stock-daily/{symbol}` | JWT (READ) | 종목별 일별 프로그램매매 |

### 재무 확장 (5 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/financial/{symbol}/financial-ratio` | JWT (READ) | 재무비율 |
| GET | `/kis/financial/{symbol}/other-ratios` | JWT (READ) | 기타 주요비율 |
| GET | `/kis/financial/{symbol}/ratio-all` | JWT (READ) | 재무비율 종합 |
| GET | `/kis/financial/{symbol}/dividend-rate` | JWT (READ) | 배당수익률 |
| GET | `/kis/financial/{symbol}/market-value` | JWT (READ) | 시장가치 |

### 신용/대차 확장 (4 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/credit/by-company/{symbol}` | JWT (READ) | 증권사별 신용잔고 |
| GET | `/kis/credit/daily/{symbol}` | JWT (READ) | 일별 신용잔고 |
| GET | `/kis/credit/daily-loan/{symbol}` | JWT (READ) | 일별 대출 거래 |
| GET | `/kis/lendable/{symbol}` | JWT (READ) | 대차 가능 |

### 기업이벤트 확장 (13 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/corporate/{symbol}/dividend-detail` | JWT (READ) | 배당 상세 |
| GET | `/kis/corporate/{symbol}/bonus-issue` | JWT (READ) | 무상증자 |
| GET | `/kis/corporate/{symbol}/paidin-capital` | JWT (READ) | 유상증자 |
| GET | `/kis/corporate/{symbol}/rev-split` | JWT (READ) | 액면분할 |
| GET | `/kis/corporate/{symbol}/cap-dcrs` | JWT (READ) | 감자 |
| GET | `/kis/corporate/{symbol}/merger-split` | JWT (READ) | 합병/분할 |
| GET | `/kis/corporate/{symbol}/sharehld-meet` | JWT (READ) | 주주총회 |
| GET | `/kis/corporate/{symbol}/list-info` | JWT (READ) | 상장정보 |
| GET | `/kis/corporate/{symbol}/mand-deposit` | JWT (READ) | 의무예치 |
| GET | `/kis/corporate/{symbol}/pub-offer` | JWT (READ) | 공모 |
| GET | `/kis/corporate/{symbol}/forfeit` | JWT (READ) | 실권 |
| GET | `/kis/corporate/{symbol}/purreq` | JWT (READ) | 매수청구 |
| GET | `/kis/corporate/{symbol}/period-rights` | JWT (READ) | 기간 권리 |

### 지수 확장 (5 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/index/{code}/tick` | JWT (READ) | 지수 틱 시세 |
| GET | `/kis/index/{code}/time` | JWT (READ) | 지수 시간별 시세 |
| GET | `/kis/index/{code}/category` | JWT (READ) | 업종별 시세 |
| GET | `/kis/index-chart/{code}` | JWT (READ) | 지수 일별 차트 |
| GET | `/kis/index-chart/{code}/time` | JWT (READ) | 지수 분봉 차트 |

### 시장/검색/관심종목 (10 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/market-time` | JWT (READ) | 장운영시간 |
| GET | `/kis/market/time` | JWT (READ) | 장운영시간 (호환) |
| GET | `/kis/holiday` | JWT (READ) | 휴장일 확인 |
| GET | `/kis/market/holiday` | JWT (READ) | 휴장일 확인 (호환) |
| GET | `/kis/mktfunds` | JWT (READ) | 시장 자금 동향 |
| GET | `/kis/psearch/titles` | JWT (READ) | 저장 조건검색식 목록 |
| GET | `/kis/psearch/result` | JWT (READ) | 조건검색 실행 |
| GET | `/kis/watchlist/groups` | JWT (READ) | 관심종목 그룹 목록 |
| GET | `/kis/watchlist/groups/{group_id}/stocks` | JWT (READ) | 그룹 내 종목 |
| GET | `/kis/watchlist/multi-price` | JWT (READ) | 복수 종목 시세 |

### 계좌 확장 (12 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/account/balance-v2` | JWT (TRADE) | 계좌 잔고 v2 |
| GET | `/kis/account/realized-pl` | JWT (TRADE) | 실현 손익 |
| GET | `/kis/account/credit-amount` | JWT (TRADE) | 신용 주문가능 |
| GET | `/kis/account/cancel-available` | JWT (TRADE) | 정정/취소 가능 주문 |
| GET | `/kis/account/period-trade-profit` | JWT (TRADE) | 기간 매매 손익 |
| GET | `/kis/account/after-hour-balance` | JWT (TRADE) | 시간외 잔고 |
| GET | `/kis/account/margin` | JWT (TRADE) | 통합증거금 |
| GET | `/kis/pension/balance` | JWT (TRADE) | 연금 잔고 |
| GET | `/kis/pension/daily-ccld` | JWT (TRADE) | 연금 일별 체결 |
| GET | `/kis/pension/deposit` | JWT (TRADE) | 연금 예수금 |
| GET | `/kis/pension/present-balance` | JWT (TRADE) | 연금 현재잔고 |
| GET | `/kis/pension/orderable` | JWT (TRADE) | 연금 주문가능 |

### 주문 (6 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/kis/order/cash` | JWT (TRADE) | 현금 주문 |
| POST | `/kis/order/credit` | JWT (TRADE) | 신용 주문 |
| POST | `/kis/order/cancel` | JWT (TRADE) | 주문 정정/취소 |
| POST | `/kis/order/reserve` | JWT (TRADE) | 예약 주문 |
| GET | `/kis/order/reserve-list` | JWT (TRADE) | 예약 주문 체결 내역 |
| DELETE | `/kis/order/reserve/{order_id}` | JWT (TRADE) | 예약 주문 취소 |

### 기타 (2 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/compound-interest` | JWT (READ) | 복리 계산 |
| GET | `/kis/{symbol}/daily-overtime-price` | JWT (READ) | 시간외일자별주가 |

---

## KIS 해외주식 확장 (72 endpoints)

**Prefix**: `/kis/overseas` | **Router**: `kis_overseas_full.py`

### 시세 (20 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/overseas/stock/{exchange}/{symbol}/price` | JWT (READ) | 해외 현재가 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/price-detail` | JWT (READ) | 해외 시세 상세 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/daily` | JWT (READ) | 해외 일별 시세 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/asking` | JWT (READ) | 해외 호가 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/ccnl` | JWT (READ) | 해외 체결 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/daily-chart` | JWT (READ) | 해외 일별 차트 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/time-chart` | JWT (READ) | 해외 시간별 차트 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/index-chart` | JWT (READ) | 해외 지수 차트 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/daily-index` | JWT (READ) | 해외 지수 일별 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/stock-detail` | JWT (READ) | 해외 종목 상세 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/search-info` | JWT (READ) | 해외 종목 검색 정보 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/industry-theme` | JWT (READ) | 해외 업종 테마 |
| GET | `/kis/overseas/stock/search` | JWT (READ) | 해외 종목 검색 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/news` | JWT (READ) | 해외 종목 뉴스 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/market-cap` | JWT (READ) | 해외 시가총액 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/volume` | JWT (READ) | 해외 체결강도 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/updown` | JWT (READ) | 해외 등락률 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/delayed-asking` | JWT (READ) | 아시아 지연호가 |
| GET | `/kis/overseas/market-time` | JWT (READ) | 해외 장 운영시간 |
| GET | `/kis/overseas/holiday` | JWT (READ) | 해외 휴장일 |

### 계좌/주문 (18 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/overseas/stock/balance-full` | JWT (TRADE) | 해외 잔고 상세 |
| GET | `/kis/overseas/stock/present-balance` | JWT (TRADE) | 해외 현재 잔고 |
| GET | `/kis/overseas/stock/payment-balance` | JWT (TRADE) | 해외 결제기준 잔고 |
| GET | `/kis/overseas/stock/open-orders` | JWT (TRADE) | 해외 미체결 |
| GET | `/kis/overseas/stock/daily-ccld` | JWT (TRADE) | 해외 일별 체결 |
| GET | `/kis/overseas/stock/daily-order` | JWT (TRADE) | 해외 일별 주문 |
| GET | `/kis/overseas/stock/period-ccld` | JWT (TRADE) | 해외 기간 체결 |
| GET | `/kis/overseas/stock/period-profit` | JWT (TRADE) | 해외 기간 손익 |
| GET | `/kis/overseas/stock/period-trans` | JWT (TRADE) | 해외 기간 거래 |
| GET | `/kis/overseas/stock/unsettled` | JWT (TRADE) | 해외 미결제 |
| GET | `/kis/overseas/stock/orderable` | JWT (TRADE) | 해외 주문가능금액 |
| POST | `/kis/overseas/stock/order` | JWT (TRADE) | 해외 주문 |
| POST | `/kis/overseas/stock/order/cancel` | JWT (TRADE) | 해외 주문 취소 |
| POST | `/kis/overseas/stock/order/reserve` | JWT (TRADE) | 해외 예약 주문 |
| GET | `/kis/overseas/stock/reserve-list` | JWT (TRADE) | 해외 예약 주문 목록 |
| GET | `/kis/overseas/stock/reserve-ccnl` | JWT (TRADE) | 해외 예약 주문 체결 |
| POST | `/kis/overseas/stock/daytime-order` | JWT (TRADE) | 해외 주간 주문 |
| POST | `/kis/overseas/stock/daytime-order/cancel` | JWT (TRADE) | 해외 주간 주문 취소 |

### 분석 (12 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/overseas/stock/{exchange}/{symbol}/price-fluct` | JWT (READ) | 가격급등락 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/trade-turnover` | JWT (READ) | 거래회전율순위 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/ccnl-trend` | JWT (READ) | 체결추이 |
| GET | `/kis/overseas/stock/{exchange}/industry-price` | JWT (READ) | 업종별코드 |
| GET | `/kis/overseas/stock/{exchange}/{symbol}/rights-ice` | JWT (READ) | 권리종합 |
| GET | `/kis/overseas/stock/brknews` | JWT (READ) | 해외속보 제목 |
| GET | `/kis/overseas/stock/{symbol}/colable` | JWT (READ) | 담보대출 가능종목 |
| GET | `/kis/overseas/stock/foreign-margin` | JWT (READ) | 외화증거금 |
| GET | `/kis/overseas/stock/algo-ordno` | JWT (READ) | 알고리즘 주문번호 |
| GET | `/kis/overseas/stock/algo-ccnl` | JWT (READ) | 알고리즘 체결 |
| GET | `/kis/overseas/futureoption/{symbol}/investor-trend` | JWT (READ) | 투자자 미결제 추이 |
| GET | `/kis/overseas/futureoption/{symbol}/opt-price` | JWT (READ) | 해외옵션 현재가 |

### 해외선물/옵션 (22 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/overseas/futureoption/{symbol}/price` | JWT (READ) | 해외선물 현재가 |
| GET | `/kis/overseas/futureoption/{symbol}/daily-chart` | JWT (READ) | 해외선물 일별 차트 |
| GET | `/kis/overseas/futureoption/{symbol}/time-chart` | JWT (READ) | 해외선물 시간 차트 |
| GET | `/kis/overseas/futureoption/{symbol}/opt-chart` | JWT (READ) | 해외옵션 시간 차트 |
| GET | `/kis/overseas/futureoption/{symbol}/contract` | JWT (READ) | 해외선물 계약 상세 |
| GET | `/kis/overseas/futureoption/{symbol}/opt-detail` | JWT (READ) | 해외옵션 상세 |
| GET | `/kis/overseas/futureoption/balance` | JWT (TRADE) | 해외선물 잔고 |
| GET | `/kis/overseas/futureoption/ccnl` | JWT (TRADE) | 해외선물 체결 |
| GET | `/kis/overseas/futureoption/deposit` | JWT (TRADE) | 해외선물 예수금 |
| GET | `/kis/overseas/futureoption/margin` | JWT (TRADE) | 해외선물 증거금 |
| POST | `/kis/overseas/futureoption/order` | JWT (TRADE) | 해외선물 주문 |
| POST | `/kis/overseas/futureoption/order/cancel` | JWT (TRADE) | 해외선물 주문 취소 |
| GET | `/kis/overseas/futureoption/{symbol}/tick-ccnl` | JWT (READ) | 체결추이(틱) |
| GET | `/kis/overseas/futureoption/{symbol}/daily-ccnl` | JWT (READ) | 체결추이(일별) |
| GET | `/kis/overseas/futureoption/{symbol}/weekly-ccnl` | JWT (READ) | 체결추이(주간) |
| GET | `/kis/overseas/futureoption/{symbol}/monthly-ccnl` | JWT (READ) | 체결추이(월간) |
| GET | `/kis/overseas/futureoption/{symbol}/opt-asking` | JWT (READ) | 해외옵션 호가 |
| GET | `/kis/overseas/futureoption/{symbol}/opt-detail-info` | JWT (READ) | 해외옵션 종목상세 |
| GET | `/kis/overseas/futureoption/{symbol}/opt-tick-ccnl` | JWT (READ) | 옵션 체결추이(틱) |
| GET | `/kis/overseas/futureoption/{symbol}/opt-daily-ccnl` | JWT (READ) | 옵션 체결추이(일별) |
| GET | `/kis/overseas/futureoption/{symbol}/opt-weekly-ccnl` | JWT (READ) | 옵션 체결추이(주간) |
| GET | `/kis/overseas/futureoption/{symbol}/opt-monthly-ccnl` | JWT (READ) | 옵션 체결추이(월간) |

---

## KIS 선물/옵션 확장 (25 endpoints)

**Prefix**: `/kis/futures` | **Router**: `kis_futures_full.py`

### 시세 (11 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/futures/{symbol}/price` | JWT (READ) | 선물/옵션 현재가 |
| GET | `/kis/futures/{symbol}/asking` | JWT (READ) | 선물/옵션 호가 |
| GET | `/kis/futures/{symbol}/daily-chart` | JWT (READ) | 선물/옵션 일별 차트 |
| GET | `/kis/futures/{symbol}/time-chart` | JWT (READ) | 선물/옵션 분봉 차트 |
| GET | `/kis/futures/{symbol}/exp-price` | JWT (READ) | 선물 예상가 추이 |
| GET | `/kis/futures/board/futures` | JWT (READ) | 선물 현황판 |
| GET | `/kis/futures/display/futures` | JWT (READ) | 선물 현황판 (호환) |
| GET | `/kis/futures/board/option-list` | JWT (READ) | 옵션 종목 목록 |
| GET | `/kis/futures/display/options` | JWT (READ) | 옵션 종목 목록 (호환) |
| GET | `/kis/futures/board/callput` | JWT (READ) | 콜풋 현황판 |
| GET | `/kis/futures/board/top` | JWT (READ) | 선물 상위 |

### 계좌/주문 (10 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/futures/balance` | JWT (TRADE) | 선물 잔고 |
| GET | `/kis/futures/balance/settlement-pl` | JWT (TRADE) | 선물 정산 손익 |
| GET | `/kis/futures/balance/valuation-pl` | JWT (TRADE) | 선물 평가 손익 |
| GET | `/kis/futures/ccnl` | JWT (TRADE) | 선물 체결 내역 |
| GET | `/kis/futures/ccnl-bstime` | JWT (TRADE) | 선물 체결 시간별 |
| GET | `/kis/futures/daily-fee` | JWT (TRADE) | 선물 일별 수수료 |
| GET | `/kis/futures/deposit` | JWT (TRADE) | 선물 예수금 |
| GET | `/kis/futures/orderable/{symbol}` | JWT (TRADE) | 선물 주문가능 |
| POST | `/kis/futures/order` | JWT (TRADE) | 선물 주문 |
| POST | `/kis/futures/order/cancel` | JWT (TRADE) | 선물 주문 취소 |

### 야간 선물 (4 endpoints)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/futures/ngt/balance` | JWT (TRADE) | 야간 선물 잔고 |
| GET | `/kis/futures/ngt/ccnl` | JWT (TRADE) | 야간 선물 체결 |
| GET | `/kis/futures/ngt/orderable/{symbol}` | JWT (TRADE) | 야간 선물 주문가능 |
| GET | `/kis/futures/ngt/margin` | JWT (TRADE) | 야간 증거금 |

---

## KIS ELW 확장 (21 endpoints)

**Prefix**: `/kis/elw` | **Router**: `kis_elw_full.py`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/elw/{symbol}/compare-stocks` | JWT (READ) | 비교대상종목 |
| GET | `/kis/elw/cond-search` | JWT (READ) | 조건검색 |
| GET | `/kis/elw/expiration-stocks` | JWT (READ) | 만기예정/만기종목 |
| GET | `/kis/elw/indicator-rank` | JWT (READ) | 지표순위 |
| GET | `/kis/elw/{symbol}/indicator-trend/ccnl` | JWT (READ) | 투자지표추이 (체결) |
| GET | `/kis/elw/{symbol}/indicator-trend/daily` | JWT (READ) | 투자지표추이 (일별) |
| GET | `/kis/elw/{symbol}/indicator-trend/minute` | JWT (READ) | 투자지표추이 (분별) |
| GET | `/kis/elw/{symbol}/lp-trade-trend` | JWT (READ) | LP매매추이 |
| GET | `/kis/elw/newly-listed` | JWT (READ) | 신규상장종목 |
| GET | `/kis/elw/quick-change` | JWT (READ) | 당일급변종목 |
| GET | `/kis/elw/sensitivity-rank` | JWT (READ) | 민감도순위 |
| GET | `/kis/elw/{symbol}/sensitivity-trend/ccnl` | JWT (READ) | 민감도추이 (체결) |
| GET | `/kis/elw/{symbol}/sensitivity-trend/daily` | JWT (READ) | 민감도추이 (일별) |
| GET | `/kis/elw/udrl-asset-list` | JWT (READ) | 기초자산 목록 |
| GET | `/kis/elw/udrl-asset-price` | JWT (READ) | 기초자산별 종목시세 |
| GET | `/kis/elw/updown-rate` | JWT (READ) | 상승률순위 |
| GET | `/kis/elw/{symbol}/volatility-trend/ccnl` | JWT (READ) | 변동성추이 (체결) |
| GET | `/kis/elw/{symbol}/volatility-trend/daily` | JWT (READ) | 변동성추이 (일별) |
| GET | `/kis/elw/{symbol}/volatility-trend/minute` | JWT (READ) | 변동성추이 (분별) |
| GET | `/kis/elw/{symbol}/volatility-trend/tick` | JWT (READ) | 변동성추이 (틱) |
| GET | `/kis/elw/volume-rank` | JWT (READ) | 거래량순위 |

---

## KIS 채권 확장 (15 endpoints)

**Prefix**: `/kis/bond` | **Router**: `kis_bond_full.py`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/bond/{bond_code}/price-full` | JWT (READ) | 채권 현재가 상세 |
| GET | `/kis/bond/{bond_code}/asking` | JWT (READ) | 채권 호가 |
| GET | `/kis/bond/{bond_code}/daily-full` | JWT (READ) | 채권 일별 시세 상세 |
| GET | `/kis/bond/{bond_code}/daily-chart` | JWT (READ) | 채권 일별 차트 |
| GET | `/kis/bond/{bond_code}/issue-info` | JWT (READ) | 채권 발행정보 |
| GET | `/kis/bond/{bond_code}/avg-unit` | JWT (READ) | 채권 평균단가 |
| GET | `/kis/bond/search-full` | JWT (READ) | 채권 검색 상세 |
| GET | `/kis/bond/balance` | JWT (TRADE) | 채권 잔고 |
| GET | `/kis/bond/ccnl` | JWT (TRADE) | 채권 체결 내역 |
| GET | `/kis/bond/daily-ccld` | JWT (TRADE) | 채권 일별 체결 |
| GET | `/kis/bond/orderable` | JWT (TRADE) | 채권 주문가능 |
| GET | `/kis/bond/cancel-available` | JWT (TRADE) | 채권 정정/취소 가능 |
| POST | `/kis/bond/buy` | JWT (TRADE) | 채권 매수 |
| POST | `/kis/bond/sell` | JWT (TRADE) | 채권 매도 |
| POST | `/kis/bond/cancel` | JWT (TRADE) | 채권 주문 취소 |

---

## KIS ETF 확장 (5 endpoints)

**Prefix**: `/kis/etf` | **Router**: `kis_etf_full.py`

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| GET | `/kis/etf/{symbol}/component-stocks` | JWT (READ) | ETF 구성종목시세 |
| GET | `/kis/etf/{symbol}/price` | JWT (READ) | ETF/ETN 현재가 |
| GET | `/kis/etf/{symbol}/nav-daily` | JWT (READ) | NAV 비교추이 (일별) |
| GET | `/kis/etf/{symbol}/nav-time` | JWT (READ) | NAV 비교추이 (분별) |
| GET | `/kis/etf/{symbol}/nav-trend` | JWT (READ) | NAV 비교추이 (종목) |

---

## LS Securities OpenAPI Direct (142 endpoints)

**Prefix**: `/ls` | **Auth**: `RequireRead()` 전체 | **Client**: `LSAPIClient` (DI singleton, OAuth2 자동 인증)

### 주식 시세 -- `/ls/market` (25 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/market/orderbook/{symbol}` | t1101 | 주식현재가호가 |
| GET | `/ls/market/price/{symbol}` | t1102 | 주식현재가(시세) |
| GET | `/ls/market/memo/{symbol}` | t1104 | 주식시세메모 |
| GET | `/ls/market/pivot/{symbol}` | t1105 | 피봇/디마크/전환점 |
| GET | `/ls/market/after-hours-volume/{symbol}` | t1109 | 시간외체결량 |
| GET | `/ls/market/time-trade/{symbol}` | t1301 | 시간대별체결 |
| GET | `/ls/market/minute/{symbol}` | t1302 | 분별체결 |
| GET | `/ls/market/period/{symbol}` | t1305 | 기간별시세 |
| GET | `/ls/market/trade-chart/{symbol}` | t1308 | 체결강도추이 |
| GET | `/ls/market/daily-tick/{symbol}` | t1310 | 일별거래량 |
| GET | `/ls/market/managed-stocks` | t1404 | 관리종목 |
| GET | `/ls/market/warning-stocks` | t1405 | 투자경고/위험 |
| GET | `/ls/market/low-liquidity` | t1410 | 저유동성 |
| GET | `/ls/market/limit-prices` | t1422 | 상/하한가 |
| GET | `/ls/market/near-limit` | t1427 | 상/하한가근접 |
| GET | `/ls/market/volume-surge` | t1442 | 거래량급증 |
| GET | `/ls/market/price-band/{symbol}` | t1449 | 가격대별매매비중 |
| GET | `/ls/market/after-hours-single/{symbol}` | t1471 | 시간외단일가 |
| GET | `/ls/market/after-hours-expected/{symbol}` | t1475 | 시간외예상체결 |
| GET | `/ls/market/foreign-inst/{symbol}` | t1486 | 외인/기관별 종목매매동향 |
| GET | `/ls/market/expected-volume` | t1488 | 예상체결잔량 |
| GET | `/ls/market/multi-time` | t8407 | 복수종목시간대별체결 |
| GET | `/ls/market/current/{symbol}` | t8450 | 주식현재가조회 |
| GET | `/ls/market/trade-detail/{symbol}` | t8454 | 시간대체결상세 |
| GET | `/ls/market/index-stocks/{index_code}` | t9945 | 지수구성종목 |

### 주식 차트 -- `/ls/chart` (8 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/chart/investor-trade` | t1665 | 투자자매매종합 |
| GET | `/ls/chart/stock/{symbol}` | t8410 | 주식차트(일주월) |
| GET | `/ls/chart/tick/{symbol}` | t8411 | 주식틱차트 |
| GET | `/ls/chart/minute/{symbol}` | t8412 | 주식분봉차트 |
| GET | `/ls/chart/wm/{symbol}` | t8413 | 주식차트(주/월) |
| GET | `/ls/chart/timeseries/{symbol}` | t8415 | 주식시계열 |
| GET | `/ls/chart/intraday/{symbol}` | t8416 | 장중차트 |
| GET | `/ls/chart/all-stock` | t8453 | 전종목차트 |

### 상위종목/검색 -- `/ls/ranking` (16 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/ranking/price-change` | t1441 | 등락률순위 |
| GET | `/ls/ranking/volume` | t1452 | 거래량순위 |
| GET | `/ls/ranking/amount` | t1463 | 거래대금순위 |
| GET | `/ls/ranking/change-ratio` | t1466 | 등락비율순위 |
| GET | `/ls/ranking/price-surge` | t1481 | 급등주 |
| GET | `/ls/ranking/price-drop` | t1482 | 급락주 |
| GET | `/ls/ranking/expected-volume` | t1489 | 예상체결량순위 |
| GET | `/ls/ranking/tick-count` | t1491 | 틱카운트순위 |
| GET | `/ls/ranking/jiga` | t1492 | 시가총액순위 |
| GET | `/ls/ranking/theme-group` | t1809 | 테마그룹 |
| GET | `/ls/ranking/theme-search/{keyword}` | t1825 | 테마검색 |
| GET | `/ls/ranking/group-list` | t1826 | 그룹목록 |
| GET | `/ls/ranking/stock-search/{keyword}` | t1833 | 종목검색 |
| GET | `/ls/ranking/condition-search` | t1857 | 조건검색 |
| GET | `/ls/ranking/condition-search-v2` | t1860 | 조건검색v2 |
| GET | `/ls/ranking/condition-list` | t1866 | 조건검색목록 |

### 기업정보/재무 -- `/ls/invest` (7 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/invest/financial/{symbol}` | t3102 | 재무 |
| GET | `/ls/invest/financial-ratio/{symbol}` | t3202 | 재무비율 |
| GET | `/ls/invest/company/{symbol}` | t3320 | 기업정보 |
| GET | `/ls/invest/theme/{symbol}` | t3341 | 테마 |
| GET | `/ls/invest/news/{symbol}` | t3401 | 뉴스 |
| GET | `/ls/invest/consensus/{symbol}` | t3518 | 컨센서스 |
| GET | `/ls/invest/credit/{symbol}` | t8428 | 신용잔고 |

### 업종 -- `/ls/industry` (9 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/industry/price/{upcode}` | t1514 | 업종현재가 |
| GET | `/ls/industry/master` | t8424 | 전체업종마스터 |
| GET | `/ls/industry/time/{upcode}` | t1485 | 업종시간별 |
| GET | `/ls/industry/list` | t1511 | 업종목록 |
| GET | `/ls/industry/compare` | t1516 | 업종비교 |
| GET | `/ls/industry/chart-invest/{upcode}` | t4203 | 업종차트투자자 |
| GET | `/ls/industry/tick-chart/{upcode}` | t8417 | 업종틱차트 |
| GET | `/ls/industry/minute-chart/{upcode}` | t8418 | 업종분봉차트 |
| GET | `/ls/industry/daily-chart/{upcode}` | t8419 | 업종일봉차트 |

### 공매도/뉴스/종목마스터 -- `/ls/etc` (4 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/etc/short-sell/{symbol}` | t1403 | 공매도 |
| GET | `/ls/etc/broker-trade/{symbol}` | t1764 | 증권사별매매동향 |
| GET | `/ls/etc/news` | CLNAQ00100 | 뉴스목록 |
| GET | `/ls/etc/stock-master` | t8436 | 종목마스터 |

### ELW -- `/ls/etc/elw` (12 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/etc/elw/current/{symbol}` | t1950 | ELW현재가 |
| GET | `/ls/etc/elw/orderbook/{symbol}` | t1951 | ELW호가 |
| GET | `/ls/etc/elw/time-trade/{symbol}` | t1954 | ELW시간대체결 |
| GET | `/ls/etc/elw/invest-info/{symbol}` | t1958 | ELW투자정보 |
| GET | `/ls/etc/elw/lp-orderbook/{symbol}` | t1959 | ELW LP호가 |
| GET | `/ls/etc/elw/sensitivity/{symbol}` | t1960 | ELW민감도 |
| GET | `/ls/etc/elw/compare/{symbol}` | t1961 | ELW비교 |
| GET | `/ls/etc/elw/search` | t1964 | ELW검색 |
| GET | `/ls/etc/elw/volume-rank` | t1966 | ELW거래량순위 |
| GET | `/ls/etc/elw/portfolio-lp/{symbol}` | t1971 | ELW포트폴리오LP |
| GET | `/ls/etc/elw/master` | t9941 | ELW마스터 |
| GET | `/ls/etc/elw/underlying` | t9942 | ELW기초자산 |

### ETF -- `/ls/etc/etf` (5 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/etc/etf/current/{symbol}` | t1901 | ETF현재가 |
| GET | `/ls/etc/etf/time-trade/{symbol}` | t1902 | ETF시간대체결 |
| GET | `/ls/etc/etf/nav/{symbol}` | t1903 | ETF NAV |
| GET | `/ls/etc/etf/components/{symbol}` | t1904 | ETF구성종목 |
| GET | `/ls/etc/etf/tracking-error/{symbol}` | t1906 | ETF추적오차 |

### 섹터 -- `/ls/etc/sector` (4 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/etc/sector/list` | t1531 | 테마/섹터목록 |
| GET | `/ls/etc/sector/stocks/{sector_code}` | t1532 | 섹터종목 |
| GET | `/ls/etc/sector/price/{sector_code}` | t1533 | 섹터시세 |
| GET | `/ls/etc/sector/master` | t8425 | 섹터마스터 |

### 해외주식 -- `/ls/overseas` (7 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/overseas/price/{symbol}` | g3101A | 해외주식현재가 |
| GET | `/ls/overseas/search` | g3105 | 해외주식조건검색 |
| GET | `/ls/overseas/master/{symbol}` | g3190 | 해외주식마스터 |
| GET | `/ls/overseas/tick-chart/{symbol}` | g3103 | 해외주식틱차트 |
| GET | `/ls/overseas/minute-chart/{symbol}` | g3202 | 해외주식분봉차트 |
| GET | `/ls/overseas/daily-chart/{symbol}` | g3203 | 해외주식일봉차트 |
| GET | `/ls/overseas/adjusted-chart/{symbol}` | g3204 | 해외주식수정차트 |

### 국내 선물/옵션 -- `/ls/futures` (27 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/futures/price/{symbol}` | t2101 | 선물현재가 |
| GET | `/ls/futures/orderbook/{symbol}` | t2105 | 선물호가 |
| GET | `/ls/futures/option-price/{symbol}` | t2106 | 옵션현재가 |
| GET | `/ls/futures/time-trade/{symbol}` | t2301 | 선물시간대체결 |
| GET | `/ls/futures/spread/{symbol}` | t2302 | 선물스프레드 |
| GET | `/ls/futures/option-volume-rank` | t2405 | 옵션거래량순위 |
| GET | `/ls/futures/option-theory/{symbol}` | t2801 | 옵션이론가 |
| GET | `/ls/futures/option-spread/{symbol}` | t2802 | 옵션스프레드 |
| GET | `/ls/futures/option-oi` | t2810 | 옵션미결제약정 |
| GET | `/ls/futures/option-greeks/{symbol}` | t2813 | 옵션그리스 |
| GET | `/ls/futures/option-matrix` | t2830 | 옵션행사가별현황 |
| GET | `/ls/futures/option-callput` | t2835 | 콜풋비율 |
| GET | `/ls/futures/minute/{symbol}` | t8401 | 선물분단위 |
| GET | `/ls/futures/master` | t8432 | 선물마스터 |
| GET | `/ls/futures/option-master` | t8433 | 옵션마스터 |
| GET | `/ls/futures/mini-future-master` | t8434 | 미니선물마스터 |
| GET | `/ls/futures/stock-future-master` | t8435 | 주식선물마스터 |
| GET | `/ls/futures/codes` | t9943 | 선물옵션종목코드 |
| GET | `/ls/futures/commodity-codes` | t9944 | 상품선물코드 |
| GET | `/ls/futures/investor` | t2541 | 선물투자자별 |
| GET | `/ls/futures/investor-time` | t2545 | 선물투자자시간대별 |
| GET | `/ls/futures/daily-chart/{symbol}` | t2209 | 선물일봉차트 |
| GET | `/ls/futures/tick-chart/{symbol}` | t8414 | 선물틱차트 |
| GET | `/ls/futures/minute-chart/{symbol}` | t8415 | 선물분봉차트 |
| GET | `/ls/futures/daily-chart-v2/{symbol}` | t8416 | 선물일봉차트v2 |
| GET | `/ls/futures/option-sensitivity-chart` | t8429 | 옵션민감도체결차트 |
| GET | `/ls/futures/market-time` | MMDAQ91200 | 시장시간 |

### 해외선물 -- `/ls/overseas-futures` (18 endpoints)

| Method | Endpoint | TR코드 | Description |
|--------|----------|--------|-------------|
| GET | `/ls/overseas-futures/master/{symbol}` | o3101 | 해외선물마스터 |
| GET | `/ls/overseas-futures/price/{symbol}` | o3105 | 해외선물현재가 |
| GET | `/ls/overseas-futures/orderbook/{symbol}` | o3106 | 해외선물호가 |
| GET | `/ls/overseas-futures/trade/{symbol}` | o3107 | 해외선물체결 |
| GET | `/ls/overseas-futures/daily/{symbol}` | o3109 | 해외선물일별 |
| GET | `/ls/overseas-futures/time-trade/{symbol}` | o3111 | 해외선물시간대체결 |
| GET | `/ls/overseas-futures/option-price/{symbol}` | o3114 | 해외옵션현재가 |
| GET | `/ls/overseas-futures/option-daily/{symbol}` | o3116 | 해외옵션일별 |
| GET | `/ls/overseas-futures/summary` | o3121 | 해외선물종합 |
| GET | `/ls/overseas-futures/search` | o3123 | 해외선물검색 |
| GET | `/ls/overseas-futures/option-master/{symbol}` | o3125 | 해외옵션마스터 |
| GET | `/ls/overseas-futures/investor` | o3128 | 해외선물투자자별 |
| GET | `/ls/overseas-futures/oi/{symbol}` | o3135 | 해외선물미결제약정 |
| GET | `/ls/overseas-futures/price-v2/{symbol}` | o3137 | 해외선물현재가v2 |
| GET | `/ls/overseas-futures/tick-chart/{symbol}` | o3103 | 해외선물틱차트 |
| GET | `/ls/overseas-futures/minute-chart/{symbol}` | o3108 | 해외선물분봉차트 |
| GET | `/ls/overseas-futures/dayweek-chart/{symbol}` | o3117 | 해외선물일주차트 |
| GET | `/ls/overseas-futures/spread-chart/{symbol}` | o3139 | 해외선물스프레드차트 |

---

## Summary

| Category | Count |
|----------|-------|
| Backend REST endpoints | 205 |
| KIS OpenAPI endpoints (기본) | 49 |
| KIS 국내 확장 (`kis_domestic_extra`) | 109 |
| KIS 해외 확장 (`kis_overseas_full`) | 72 |
| KIS 선물/옵션 (`kis_futures_full`) | 25 |
| KIS ELW (`kis_elw_full`) | 21 |
| KIS 채권 (`kis_bond_full`) | 15 |
| KIS ETF (`kis_etf_full`) | 5 |
| LS Securities endpoints | 142 |
| WebSocket channels + REST | 6 |
| Crawler endpoints | 13 |
| TradingBot endpoints | 12 |
| **Total** | **674** |
