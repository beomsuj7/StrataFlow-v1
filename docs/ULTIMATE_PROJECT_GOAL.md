# KIS Trading Platform -- Vision & Goals

**Version**: 3.17.0 | **Status**: Development (Beta) | **Updated**: 2026-05-06

---

## Project Identity

Institutional-Grade AI Trading Platform -- Clean Architecture + Microservices 기반의 자동화 트레이딩 시스템.

**Core Value**: KIS OpenAPI + LS증권 OpenAPI를 활용한 실시간 주식 매매, AI 분석, 백테스팅, 리스크 관리를 통합한 풀스택 트레이딩 플랫폼.

---

## System Architecture

> **수치 SSOT**: 엔드포인트 수는 [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md), 프론트엔드 상세는 [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md), UI 설계는 [FRONTEND_DESIGN_SPEC.md](FRONTEND_DESIGN_SPEC.md) 참조.

7개 Docker 컨테이너로 구성된 Microservices:

```mermaid
graph LR
    FE[Frontend :30001] -->|REST/WS| BE[Backend :28001]
    BE -->|HTTP| CR[Crawler :28002]
    BE -->|HTTP| BOT[TradingBot :28003]
    BE <-->|Cache/Lock| REDIS[(Redis :6379)]
    BOT <-->|PubSub| REDIS
    BE -->|CRUD| DB[(PostgreSQL+TimescaleDB :5432)]
    CR -->|Insert| DB
    BOT -->|Trading| DB
    BE -.->|Logs| ES[(Elasticsearch :9200)]
```

---

## Services Overview

### A. Backend (FastAPI :28001) -- Central Control Tower
- **Clean Architecture**: API -> Application -> Domain -> Infrastructure
- 45개 라우터 (31 메인 + 8 market 서브 + 6 KIS extended), 210 REST/WS 엔드포인트 (Crawler/Bot 포함 235), 45개 서비스, 33개 도메인 엔티티, 18개 리포지토리 인터페이스
- JWT 인증, Idempotency (Redis 24hr), Circuit Breaker
- Transactional Outbox -> WebSocket 실시간 브로드캐스트 + ReplayBuffer
- Dashboard Summary API: 잔고/포지션/주문/전략/봇 상태 일괄 병렬 조회
- AI/LLM 통합 (GPT-4, Claude, Gemini): RAG, Vision, 센티먼트 분석, 일일 브리핑
- TradingLock (Redis 분산 잠금), GlobalRateLimiter (Redis Lua Token Bucket)
- Alembic 자동 마이그레이션 (시작 훅 `upgrade head`)
- Elasticsearch NLP 뉴스 검색 (Nori 형태소 분석기)

### B. Crawler (:28002) -- Adaptive Data Collector
- 16개 컬렉터 모듈 (뉴스, 감성분석, DART, 기관수급, 경제지표, 글로벌지수, OHLCV, 잔고 스냅샷 등)
- 적응형 스케줄러 (시장 변동성 기반 수집 주기 조절)
- 뉴스 멀티소스 수집 (Naver, Daum, Investing.com) + 중복 제거
- FinBERT 기반 감성 분석 (`snunlp/KR-FinBert-SC`, 빌드타임 캐싱, 오프라인 모드), pgvector 임베딩 (RAG 검색)
- 기관/외인 수급, 경제지표 수집
- Price Sync: KIS -> LS -> Naver 3단계 폴백 (PriceProvider 통합)
- OHLCV Sync: Naver Finance 폴백으로 일봉 10년 / 주봉 10년 / 월봉 20년 데이터 보장
- DART 공시: corpCode.xml ZIP 매핑 기반 사전 필터링 — corp_code 존재 종목만 크롤링 (ETF/ETN/SPAC 등 미대상 자동 스킵, 네거티브 캐싱)
- **AI 추천 파이프라인** (v3.15): 뉴스 감성(FinBERT) + LLM 분석(Gemini) + DART 공시 + 기술적 스크리닝(RSI/MACD/MA/거래량) → Top 30 추천 종목
  - 앙상블 스코어링: Prophet/ARIMA 시계열 예측, 기술지표, 수급, 감성 6개 시그널 통합
  - 3단계 종목 보충: LLM 추출 → 기술적 스크리닝(골든크로스/RSI과매도/거래량급증) → DART 공시 보충
  - 뉴스 감성 DB 저장, 예측값 클램핑(±30% 수익률, ±5% 정규화)

### C. TradingBot (:28003) -- Strategy Execution Engine
- 10개 전략 모듈: VWAP, MA Crossover, RSI Bollinger, Simple Momentum, ATR Trailing Stop, TWAP Execution, Backtesting Simulator 등
- **MarketRegimeDetector**: MA배열·ADX·ATR·RSI 복합 스코어링으로 상승/횡보/하락 국면 자동 판별, 위프소 방지 확정 필터
- **MetaStrategy**: 시장 국면별 서브전략 동적 활성화·자본 배분, 국면 전환 시 블렌딩 지원
- Paper Trading: 실데이터 기반 가상 매매 + DB 영속화 (queue/flush)
- Kill Switch, Fat Finger Protection, MDD 보호
- Trading Journal: DB + JSONL 이중 영속화
- PriceProvider 3단계 폴백 (KIS->LS->Naver)
- SmartOrderRouter (ADV 기반 알고리즘 자동 선택)
- TradingLock 연동 (CB OPEN 시 자동 매매 중단)
- CorrelationRisk + VolatilityScaling 리스크 규칙

### D. Frontend (Next.js 16 :30001) -- Trading Dashboard
- App Router, 23개 페이지 라우트 + 10개 뷰 컴포넌트 (총 138개 컴포넌트)
- Zustand (8 stores) + React Query (서버 상태, 17개 훅 모듈, ~465 hooks)
- **KIS OpenAPI 연동**: 6 API 모듈(~222 함수), 154 React Query hooks (~88% 연결률)
- **LS증권 OpenAPI 연동**: 10 API 모듈(~144 함수), 135 React Query hooks (~96% 연결률)
- **2-Tier Tab 구조**: mega-tab 그룹 + 서브탭 (intelligence 2그룹×5탭/market/portfolio/strategy 4개 페이지), terminal은 Flat 14 Tab
- WebSocket 실시간 시세/주문/포지션 업데이트
- Lightweight Charts (TradingView-style) + 다중 타임프레임 (일/주/월)
- AI 추천종목/예측: 독립 라우트 유지 + intelligence 페이지에 lazy-load 통합, 추천 종목 자동 로드 + 위젯 연동
- AI Intelligence 강화 (v3.11): 요약대시보드, 감성트렌드차트, 앙상블레이더, 종목비교, 워치리스트AI, 검색액션, 분석히스토리, 알림배지
- 종목명 우선 표시 UX (전체 컴포넌트 통일)
- 통합 터미널: 주문 + 차트 + 시장 개요를 하나의 페이지에서 통합
- 독립 페이지 라우트: Admin, Bot, Journal, Paper Trading, Reports, Strategy(New/Optimize)
- 통일된 페이지 레이아웃 + 페이지 전환 애니메이션 + 반응형 모바일 UI

### E. Data Layer
- **PostgreSQL + TimescaleDB**: Continuous Aggregates (100-300x faster), 압축/보존 정책
- **Redis**: 캐시 (Quote 5s, News 5m, Static 1h), Pub/Sub, 분산 락, TradingLock, RateLimiter
- **Elasticsearch + Kibana + Filebeat + APM**: 구조화 로그, NLP 뉴스 검색, ILM 정책, ML 이상 탐지, 분산 추적(APM), 로그 알림 파이프라인, 대시보드 임베딩
- **Prometheus + Grafana**: 시스템 메트릭 (CB 상태, 주문 레이턴시, 가격 프로바이더, LLM 토큰)

---

## Tech Stack

| Category | Technologies |
|----------|-------------|
| **Backend** | FastAPI 0.128+, SQLAlchemy 2.0+ (async), Pydantic 2.12+, Python 3.11+ |
| **Frontend** | Next.js 16.2, React 19.2, TypeScript 5+, TailwindCSS 3.4, Zustand 4.5, React Query 5.20 |
| **Database** | PostgreSQL 15 + TimescaleDB, Redis 7, Elasticsearch 8.11 |
| **External APIs** | KIS OpenAPI, OpenAI GPT-4, Anthropic Claude, Google Gemini |
| **DevOps** | Docker Compose, Uvicorn 0.40+, Playwright 1.42, Locust, pytest 9.0, Alembic 1.18 |
| **Observability** | ELK Stack (Elasticsearch + Filebeat + Kibana), Elastic APM, ML Anomaly Detection |
| **Messaging** | Email (SMTP), Telegram 알림, Redis Pub/Sub, Redis Streams |

---

## Expected Outcomes

**For Users**:
- Docker Compose로 10분 내 전문 트레이딩 인프라 배포
- Paper Trading + 백테스팅으로 실전 전략 리스크프리 검증
- 기술 지표 + LLM 인사이트 기반 데이터 드리븐 투자 의사결정

**For Developers**:
- Clean Architecture + Microservices 레퍼런스 구현
- 실무 금융 시스템 패턴 (Idempotency, Circuit Breaker, TimescaleDB, Outbox)

---

## Deployment

### Quick Start
```bash
git clone <repo-url> && cd StrataFlow
cp .env.example .env      # KIS API 키 설정
docker-compose up -d       # 전체 서비스 시작 (admin/admin123 자동 시딩)
./project.sh pipeline run  # AI 추천 파이프라인 실행 (선택)
python scripts/run_fullstack_verification.py  # 검증
```

### 접속 정보
| Service | URL |
|---------|-----|
| Frontend | http://localhost:30001 |
| Backend (Swagger) | http://localhost:28001/docs |
| Kibana | http://localhost:15601 |

### 기본 계정 (배포 시 자동 시딩)
- `admin/admin123` (Admin), `trader/trader123` (Trader), `viewer/viewer123` (Viewer)

### 포트 매핑
| Port | Service |
|------|---------|
| 30001 | Frontend (Next.js) |
| 28001 | Backend (FastAPI) |
| 28002 | Crawler |
| 28003 | TradingBot |
| 5432 | PostgreSQL |
| 6379 | Redis |
| 9200 | Elasticsearch |
| 15601 | Kibana |
| 8200 | APM Server |

---

## Related Docs

- [DevelopingRule.md](DevelopingRule.md) — 프로젝트 불변 규칙 + Quick Start
- [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) — 686 엔드포인트 목록
- [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md) — 프론트엔드 아키텍처

---

## Directory Structure

```
StrataFlow/
├── backend/                        # FastAPI (:28001)
│   ├── app/
│   │   ├── api/                    # [Presentation] 39 Router Files (31 main + 8 market)
│   │   │   ├── routers/            #   auth, trading, stocks, ai, admin, dashboard, kis, ls, prediction, ...
│   │   │   │   └── market/         #   analysis, macro, overview, sectors, sentiment, status, volatility, yield_curve
│   │   │   ├── schemas.py          #   Request/Response Pydantic 모델 (단일 파일)
│   │   │   ├── dependencies.py     #   FastAPI Depends 팩토리
│   │   │   └── ws_handlers.py      #   WebSocket 메시지 핸들러
│   │   ├── application/            # [Application] 45 서비스
│   │   │   ├── services/           #   비즈니스 워크플로우
│   │   │   ├── use_cases/          #   Command/Query 유스케이스
│   │   │   └── dtos/               #   계층 간 DTO
│   │   ├── domain/                 # [Domain] 순수 비즈니스 로직
│   │   │   ├── entities/           #   Order, Position, PriceAlert, ...
│   │   │   ├── value_objects/      #   Price, Quantity, Symbol
│   │   │   ├── services/           #   도메인 서비스
│   │   │   └── repositories/       #   리포지토리 인터페이스 (ABC)
│   │   ├── infrastructure/         # [Infrastructure] 외부 시스템
│   │   │   ├── cache/              #   Redis 캐시
│   │   │   ├── database/           #   SQLAlchemy 리포지토리
│   │   │   ├── external/           #   외부 API 클라이언트
│   │   │   ├── messaging/          #   WebSocket, Redis Pub/Sub, ReplayBuffer
│   │   │   ├── middleware/         #   Rate Limit, Compression, Logging
│   │   │   ├── security/           #   JWT, 암호화
│   │   │   └── monitoring/         #   Prometheus, AI 모니터링
│   │   ├── features/              # [Feature Modules]
│   │   │   ├── llm/               #   RAG, Vision, Briefing, Earnings
│   │   │   ├── analysis/          #   Anomaly, Topic, Insider
│   │   │   ├── cost_model/        #   수수료/슬리피지
│   │   │   ├── nlp/               #   NER, 개체명 추출
│   │   │   └── portfolio/         #   리밸런싱 로직
│   │   ├── worker/                # 백그라운드 워커
│   │   └── core/                  # 공통 유틸 (errors, json, monitoring)
│   └── tests/                     # ~135 테스트 파일
│
├── crawler/                       # Crawler (:28002)
│   ├── app/
│   │   ├── collectors/            #   16개 수집 모듈
│   │   ├── pipeline/              #   데이터 검증/전처리
│   │   ├── scheduler.py           #   적응형 스케줄러
│   │   ├── core/                  #   브라우저/프록시/헤더
│   │   ├── utils/                 #   유틸리티
│   │   └── api/                   #   크롤러 API
│   └── tests/
│
├── tradingbot/                    # TradingBot (:28003)
│   ├── app/
│   │   ├── strategies/            #   10개 전략 모듈
│   │   ├── engine.py              #   트레이딩 엔진
│   │   ├── journal.py             #   트레이딩 저널 (DB + JSONL)
│   │   ├── services/              #   리스크 관리, 시그널 디바운싱
│   │   ├── paper_trading/         #   모의 거래 엔진
│   │   ├── repositories/          #   데이터 접근 계층
│   │   └── config/                #   동적 설정
│   └── tests/
│
├── shared/                        # 공유 라이브러리
│   ├── core/                      #   Config, Logger, Constants, Exceptions
│   │   └── resilience/            #   Circuit Breaker, Rate Limiter, Retry, TradingLock, LLM Cache
│   ├── clients/                   #   KIS, LS, Naver, LLM, Redis, Email, Notification, Crawler 클라이언트
│   ├── database/                  #   ORM 모델, Session, Repository, TimescaleDB
│   ├── analysis/                  #   상관관계, 공적분, 스크리닝
│   ├── backtesting/               #   백테스팅 엔진 프레임워크
│   ├── indicators/                #   기술적 지표 (MACD, MA, RSI, BB, ADX, ATR)
│   ├── strategies/                #   Pairs, Grid Trading
│   ├── execution/                 #   TWAP/VWAP/Iceberg 실행기, SmartOrderRouter
│   ├── risk/                      #   리스크 규칙 엔진
│   └── tests/
│
├── frontend/                      # Next.js 16 (:30001) -- 별도 FRONTEND_FUNCTION_LIST.md 참조
├── infra/                         # 인프라 설정 (Docker, ES, PostgreSQL, Grafana)
├── infra_tests/                   # 인프라 테스트
├── scripts/                       # 검증/배포 스크립트
├── alembic/                       # DB 마이그레이션
├── docker-compose.yml
├── pyproject.toml
└── pytest.ini
```

---

## Backend Module Detail

### Application Layer -- Key Services

| Service | Role | Key Logic |
|---------|------|-----------|
| `create_order_service` | 주문 생성 파이프라인 | market hours → circuit breaker → account → price deviation → KIS broker → DB persist + outbox event (atomic) |
| `order_management_service` | 주문 관리 | 취소 시 BUY reserved_cash 반환 |
| `account_sync` | KIS 계좌 동기화 | reserved_cash 보존 (이중 지출 방지) |
| `trading_service` | 주문 오케스트레이션 | 검증 → KIS API → DB 저장 → Redis Pub/Sub → 알림 |
| `ai_service` | LLM 통합 | GPT-4/Claude 라우팅 |
| `backtest` | 백테스팅 엔진 | 히스토리컬 데이터 → 전략 실행 → 메트릭 계산 |
| `portfolio_service` | 포트폴리오 관리 | trade marker profit = BUY fill cost basis 기반 |
| `price_alert_service` | 가격 알림 | ABOVE/BELOW + PERCENT_UP/DOWN |
| `market_data (router)` | OHLCV 조회 | KIS → Naver Finance 폴백 → DB 폴백 |

### Domain Layer

**Entities**: `Order`, `Position`, `Account`, `User`, `Strategy`, `Trade`, `PriceAlert`, `WatchlistGroup`, `Note`, `UserProfile`

**Value Objects**: `Price`, `Quantity`, `Symbol`, `DateRange` (frozen)

### Infrastructure Layer

| Module | Key Features |
|--------|-------------|
| `database/` | PostgreSQL+TimescaleDB, Continuous Aggregates, 압축/보존 정책 |
| `cache/` | Redis 멀티레벨 캐싱 (L1: in-memory, L2: Redis), TTL 차등 |
| `external/` | KIS API, OpenAI, Anthropic 클라이언트, 재시도 로직 |
| `websocket/` | WebSocket 매니저 + Redis Pub/Sub 분산, ReplayBuffer |
| `middleware/` | RateLimit (token bucket), Compression (Brotli+Gzip), RequestLogging |
| `security/` | JWT (HS256), bcrypt, Redis 블랙리스트 |
| `resilience/` | Circuit Breaker, Exponential Backoff+Jitter, TradingLock, GlobalRateLimiter |

### Background Workers

| Worker | Role |
|--------|------|
| `market_data_consumer` | Redis Pub/Sub → in-memory 캐시 → DB 배치 저장 |
| `dlq_processor` | 실패 메시지 재처리 (exponential backoff) |
| `price_alert_evaluator` | 실시간 tick → 사용자 알림 매칭 → outbox event |
| `outbox_event_dispatcher` | outbox DB (PENDING) → WebSocket room 라우팅 (2s 주기) |

---

## Data Flow Diagrams

### Order Execution Flow

```
User → Frontend → POST /trading/orders (Idempotency-Key)
  → Backend API Layer
    → Redis: 멱등성 키 체크 (중복 시 캐시 응답)
    → Application: 주문 검증 (잔고, 리스크, 장시간, Circuit Breaker)
    → Infrastructure: KIS API 주문 제출 (Circuit Breaker + Retry)
    → DB: OrderRepository.create() + TransactionalOutbox.add_event() (atomic)
    → Redis: 응답 캐시 (24hr)
  → Response → Frontend (Optimistic UI)
  → OutboxEventDispatcher (비동기): DB outbox → WebSocket broadcast
```

### Real-time Market Data Flow

```
KIS WebSocket → Backend KIS Bridge
  → Redis Pub/Sub (market_data channel)
    → Frontend WebSocket (차트 업데이트)
    → TradingBot (전략 계산 → 시그널 생성)
    → Worker (DB 배치 저장)
    → PriceAlertEvaluator (알림 매칭 → outbox event)
```

### Crawler → Backend → Frontend Flow

```
CrawlerScheduler (3min 적응형)
  → NewsAggregator: 병렬 수집 → 중복제거 → 감성분석 → 벡터화
  → DartCrawler: corpCode.xml ZIP매핑 → corp_code 대상 종목만 공시/재무 수집 (사전 필터링)
  → OHLCVSync: KIS→Naver 폴백 (일봉 10년/주봉 10년/월봉 20년)
  → DB 벌크 삽입 (news, embeddings, disclosures, financials, market_data)
  → Backend API: GET /ai/news/*, /stocks/{symbol}/disclosures
  → Frontend: 뉴스 피드 + 센티먼트 + DART 공시 + AI 추천종목
```

### Trading Bot Strategy Loop

```
Main Loop:
  1. WebSocket tick 수신
  2. Indicator 계산 (MA, RSI, MACD, ...)
  3. Strategy.on_data() → BUY/SELL/HOLD 시그널
  4. Pre-trade 체크 (리스크 한도, Kill Switch, Fat Finger)
  5. Paper Mode → PaperTradingEngine / Live Mode → Backend API
  6. Journal 기록 (DB + JSONL)
  7. flush_persistence() 매 사이클
```

---

## Cross-Module Dependency Graph

```
                      ┌──────────────┐
                      │    SHARED    │ ← 모든 서비스가 의존
                      │   (Library)  │
                      └───┬──────┬───┘
                          │      │
         ┌────────────────┘      └────────────────┐
         ▼                                        ▼
    ┌─────────┐                            ┌───────────┐
    │ BACKEND │◄───── REST/WS ─────────────┤ FRONTEND  │
    └────┬────┘                            └───────────┘
         │
         ├── HTTP ──► CRAWLER
         ├── HTTP ──► TRADINGBOT
         └── Redis Pub/Sub ◄──► TRADINGBOT
```

**규칙**: 서비스 간 직접 import 금지. 반드시 HTTP/Redis를 통한 네트워크 통신만 허용.

---

## Key Architecture Patterns

| # | Pattern | Where |
|---|---------|-------|
| 1 | Clean Architecture (4-layer) | Backend |
| 2 | Repository Pattern | Domain ↔ Infrastructure |
| 3 | Transactional Outbox | Order → WebSocket push |
| 4 | Circuit Breaker | KIS/LS API 호출 + TradingLock 연동 |
| 5 | Event-Driven (Redis Pub/Sub) | 서비스 간 통신 |
| 6 | CQRS | Command/Query 분리 |
| 7 | Strategy Pattern | TradingBot 전략 |
| 8 | Idempotency (Redis) | 주문 중복 방지 |
| 9 | Multi-Level Cache | L1 in-memory → L2 Redis → L3 DB |
| 10 | Continuous Aggregates | TimescaleDB OHLCV 사전 집계 |
| 11 | Distributed Lock (TradingLock) | Redis SETNX 기반 분산 매매 잠금 |
| 12 | Token Bucket Rate Limiter | Redis Lua 원자적 토큰 버킷 |
| 13 | Multi-tier Price Failover | PriceProvider (KIS→LS→Naver 3단계 폴백) |
| 14 | Smart Order Routing | ADV 기반 알고리즘 자동 선택 |
| 15 | WS Replay Buffer | Per-room 링 버퍼 + 시퀀스 번호 기반 메시지 재전송 |
| 16 | Auto DB Migration | Alembic `upgrade head` 시작 훅 자동 실행 |

| Document | Description |
|----------|-------------|
| [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) | 전체 API 엔드포인트 명세 |
| [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md) | 프론트엔드 아키텍처 상세 |
| [DevelopingRule.md](DevelopingRule.md) | 개발 규칙 + Quick Start + 테스트 가이드 |
