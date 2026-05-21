<p align="center">
  <h1 align="center">StrataFlow</h1>
  <p align="center">
    <strong>알고리즘 트레이딩 플랫폼</strong>
  </p>
  <p align="center">
    풀스택 금융 시스템: FastAPI · Next.js · TimescaleDB · Elasticsearch
  </p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Next.js-16-black?logo=next.js" />
  <img src="https://img.shields.io/badge/FastAPI-0.128+-009688?logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/PostgreSQL-15_+_TimescaleDB-4169E1?logo=postgresql&logoColor=white" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" />
  <img src="https://img.shields.io/badge/License-MIT-green" />
</p>

---

## 스크린샷

<p align="center">
  <img src="docs/screenshots/dashboard.png" width="80%" alt="Dashboard" />
  <br/><em>대시보드 — 실시간 손익, 포트폴리오 트리맵, 관심종목</em>
</p>

<p align="center">
  <img src="docs/screenshots/terminal.png" width="80%" alt="Trading Terminal" />
  <br/><em>트레이딩 터미널 — 실시간 차트, 주문 패널, 기술적 지표</em>
</p>

<p align="center">
  <img src="docs/screenshots/position.png" width="80%" alt="Portfolio" />
  <br/><em>포트폴리오 — 포지션 관리, 에쿼티 커브, 손익 추적</em>
</p>

<p align="center">
  <img src="docs/screenshots/intelligence.png" width="80%" alt="AI Intelligence" />
  <br/><em>AI 인텔리전스 — 시장 지수, AI 추천, 감성분석, 뉴스</em>
</p>

<p align="center">
  <img src="docs/screenshots/scanner.png" width="80%" alt="Market Scanner" />
  <br/><em>마켓 스캐너 — 실시간 시장 현황, 순위, 업종 분석</em>
</p>

<p align="center">
  <img src="docs/screenshots/strategy.png" width="80%" alt="Strategy Builder" />
  <br/><em>전략 빌더 — 봇 모니터링, 전략 관리, 종목 유니버스</em>
</p>

<p align="center">
  <img src="docs/screenshots/setting.png" width="80%" alt="Settings" />
  <br/><em>설정 — 시스템 설정 및 환경 구성</em>
</p>

## 개요

**StrataFlow**는 한국투자증권(KIS) OpenAPI를 활용한 알고리즘 트레이딩 플랫폼입니다.  
실시간 시세 수집, 자동매매, 백테스팅, AI 분석, 리스크 관리를 하나의 플랫폼에서 제공합니다.

### 핵심 특징

- **678개 API 엔드포인트** — 206 Backend REST + KIS/LS 연동 + WebSocket + Crawler + TradingBot
- **10개 트레이딩 전략** — VWAP, MA Cross, RSI Bollinger, Pairs Trading 등
- **실시간 파이프라인** — WebSocket → Redis PubSub → TimescaleDB (100-300배 빠름)
- **3단계 시세 폴백** — KIS → LS → Naver 자동 전환
- **AI/LLM 통합** — GPT-4/Claude 기반 감성분석 및 매매 추천
- **완전한 관측성** — Elasticsearch + Kibana + 구조화 로깅

---

## 기술 스택

| 계층 | 기술 |
|------|------|
| **백엔드** | FastAPI, SQLAlchemy 2.0, Pydantic v2, Uvicorn |
| **프론트엔드** | Next.js 16, React 19, TypeScript 5, TailwindCSS, Zustand |
| **데이터베이스** | PostgreSQL 15 + TimescaleDB, Redis 7 (캐시 & PubSub) |
| **검색 & 로그** | Elasticsearch 8.11, Kibana, Filebeat |
| **트레이딩** | KIS OpenAPI (WebSocket + REST), LS API |
| **AI/ML** | OpenAI, Anthropic Claude, OpenRouter, Pandas, NumPy, TA-Lib |
| **인프라** | Docker Compose, Alembic (마이그레이션), Playwright (E2E) |

---

## 아키텍처

```mermaid
graph TD
    subgraph "Client Layer"
        Browser[Web Browser]
    end

    subgraph "Application Layer"
        Frontend[Next.js Frontend<br/>:30001]
        Backend[FastAPI Backend<br/>:28001]
        Crawler[Data Crawler<br/>:28002]
        Bot[Trading Bot<br/>:28003]
    end

    subgraph "External APIs"
        KIS[KIS OpenAPI<br/>WebSocket + REST]
        LS[LS API]
        News[News / Financial Data]
    end

    subgraph "Data Layer"
        DB[(PostgreSQL + TimescaleDB<br/>:5432)]
        Redis[(Redis<br/>:6379)]
    end

    subgraph "Observability"
        ES[(Elasticsearch :9200)]
        Kibana[Kibana :15601]
    end

    Browser -->|HTTPS/WSS| Frontend
    Frontend -->|REST API| Backend
    Backend -->|Control| Bot
    Backend -->|Trigger| Crawler
    Bot <-->|Order/Quote| KIS
    Bot <-->|Fallback| LS
    Crawler <-->|Scraping| News
    Backend <-->|Cache/PubSub| Redis
    Bot <-->|State| Redis
    Backend <-->|CRUD| DB
    Bot <-->|OHLCV/Orders| DB
    Crawler -->|Insert| DB
    Backend -.->|Logs| ES
    ES --> Kibana
```

---

## 프로젝트 구조

```
StrataFlow/
├── backend/                  # FastAPI REST API (Clean Architecture)
│   ├── app/
│   │   ├── api/              # 45 routers, WebSocket handlers
│   │   ├── application/      # 44 services, use cases
│   │   ├── domain/           # Business entities
│   │   ├── infrastructure/   # DB, cache, external clients
│   │   └── features/         # LLM, NLP, cost model
│   └── tests/                # 131 test files
│
├── frontend/                 # Next.js 16 App Router
│   └── src/
│       ├── app/              # 11 routes
│       ├── components/       # UI components (18 dirs)
│       ├── lib/              # API clients (21), hooks (50)
│       └── stores/           # Zustand (7 stores)
│
├── tradingbot/               # Automated trading engine
│   └── app/
│       ├── strategies/       # 10 trading strategies
│       ├── services/         # Risk management, signal debouncing
│       └── paper_trading/    # Simulation mode
│
├── crawler/                  # Async data collection
│   └── app/
│       ├── collectors/       # 13 data collectors
│       ├── pipeline/         # Validation & preprocessing
│       └── scheduler.py      # Adaptive scheduling
│
├── shared/                   # Shared libraries
│   ├── clients/              # KIS, LS, Naver, LLM, PriceProvider
│   ├── backtesting/          # Event-driven backtesting engine
│   ├── indicators/           # MACD, MA, RSI, Bollinger, ADX, ATR
│   ├── execution/            # TWAP/VWAP/Iceberg, SmartOrderRouter
│   └── risk/                 # Risk rules (Position, MDD, Correlation)
│
├── infra/                    # Infrastructure configs
│   ├── postgres/             # TimescaleDB init
│   ├── elasticsearch/        # ES + Filebeat configs
│   └── grafana/              # Monitoring dashboards
│
├── alembic/                  # Database migrations
├── docker-compose.yml        # Full-stack orchestration
└── docs/                     # Architecture & API documentation
```

---

## 기능

### 트레이딩 엔진
- 10개 내장 전략 (VWAP, MA Crossover, RSI+Bollinger, Pairs Trading 등)
- KIS WebSocket을 통한 실시간 주문 실행
- 모의투자 모드로 안전한 테스트 가능
- 자동 손익 계산 트레이딩 저널

### 리스크 관리
- ATR 기반 동적 손절/익절
- 포지션 사이징 (Kelly Criterion, Fixed Fractional)
- 최대 드로다운(MDD) 서킷 브레이커
- 상관관계 기반 포트폴리오 분산 검증

### 시장 데이터
- WebSocket을 통한 실시간 시세 스트리밍
- TimescaleDB 연속 집계로 과거 OHLCV 조회
- 13개 데이터 수집기 (뉴스, 감성, 기관 수급, 경제지표, DART 공시)
- 3단계 시세 제공자 폴백 (KIS → LS → Naver)

### AI/LLM 분석
- 뉴스 기사 감성분석
- AI 기반 종목 추천
- 차트 패턴 인식
- 일일 시장 브리핑 자동 생성

### 백테스팅
- 이벤트 기반 백테스팅 엔진
- 거래 비용 모델링 (수수료, 슬리페이지, 시장 충격)
- Walk-forward 최적화
- 몬테카를로 시뮬레이션

### 프론트엔드 대시보드
- 실시간 포트폴리오 모니터링
- 기술적 지표 인터랙티브 차트
- 주문 관리 인터페이스
- 전략 성과 시각화
- Mega-tab 2계층 네비게이션 구조

---

## 빠른 시작

### 사전 요구사항

- Docker & Docker Compose v2
- 라이브 트레이딩용 KIS OpenAPI App Key

### 설치

```bash
# 클론
git clone https://github.com/beomsuj7/StrataFlow.git
cd StrataFlow

# 환경 설정
cp .env.example .env
# .env 파일에서 DB_PASSWORD, REDIS_PASSWORD, JWT_SECRET_KEY 설정 (최소)
# 라이브 트레이딩: KIS_APP_KEY, KIS_APP_SECRET, KIS_ACCOUNT_NO 추가

# 전체 서비스 실행
docker compose up -d

# 확인
curl http://localhost:28001/health
```

### 접속 정보

| 서비스 | URL |
|--------|-----|
| 프론트엔드 대시보드 | http://localhost:30001 |
| 백엔드 API (Swagger) | http://localhost:28001/docs |
| Kibana (선택) | http://localhost:15601 |

### 개발용 기본 계정

> 최초 실행 시 자동 시딩 (개발 환경 전용)

| 사용자명 | 비밀번호 | 역할 |
|----------|----------|------|
| admin | admin123 | 관리자 |
| trader | trader123 | 트레이더 |

---

## 로컬 개발 환경

```bash
# Python 백엔드
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 백엔드 로컬 실행
cd backend && uvicorn app.api.main:app --reload --port 8000

# 프론트엔드
cd frontend && npm install && npm run dev

# 테스트 실행
pytest backend/tests/ -v
cd frontend && npm test
```

---

## API 개요

**678개 엔드포인트** (전체 서비스 합산):

| 모듈 | 엔드포인트 | 설명 |
|------|-----------|------|
| 인증 | 12 | 로그인, 회원가입, JWT, 비밀번호 재설정 |
| 트레이딩 | 11 | 주문, 검증, 리밸런싱, 저널 |
| 시장 분석 | 26 | 업종, 변동성, 상관관계, 감성 |
| 전략 | 16 | CRUD, 백테스팅, 최적화 |
| AI/LLM | 12 | 감성분석, 추천, 차트 분석 |
| 종목 | 10 | 시세, 검색, 재무, 지표 |
| 계좌 | 3 | 잔고, 포지션, 동기화 |
| 가격 알림 | 7 | 상한/하한/비율 조건 |
| 관심종목 | 8 | 그룹, 종목 (Redis 기반) |
| 관리자 | 10 | 헬스체크, 캐시, DLQ, 사용자 관리 |
| WebSocket | 5 | 실시간 시세, 주문, 포트폴리오, 알림 |

상세 스펙은 [docs/API_FUNCTION_LIST.md](docs/API_FUNCTION_LIST.md) 참조.

---

## 성능

| 지표 | 결과 |
|------|------|
| TimescaleDB 100만 봉 삽입 | < 1초 |
| 연속 집계 (1분 → 1일) | O(1) 조회 |
| 시계열 쿼리 vs 표준 PG | 100-300배 빠름 |
| `/health` 응답 (p95) | < 10ms |
| `/stocks/quote` 응답 (p95) | < 50ms |
| 주문 생성 (p95) | < 200ms |

---

## 환경 설정

모든 설정은 환경변수로 관리됩니다. 전체 목록과 설명은 [`.env.example`](.env.example)을 참조하세요.

주요 설정 그룹:
- **KIS API** — 트레이딩 인증정보 및 모드 (local/paper/real)
- **데이터베이스** — PostgreSQL + TimescaleDB 연결
- **Redis** — 캐시 및 PubSub
- **Elasticsearch** — 선택적 모니터링 스택
- **LLM** — AI 프로바이더 선택 및 API 키
- **보안** — JWT 시크릿, 관리자 키

---

## 문서

| 문서 | 설명 |
|------|------|
| [ULTIMATE_PROJECT_GOAL.md](docs/ULTIMATE_PROJECT_GOAL.md) | 아키텍처 비전 및 시스템 분석 |
| [API_FUNCTION_LIST.md](docs/API_FUNCTION_LIST.md) | 678개 엔드포인트 명세 |
| [FRONTEND_FUNCTION_LIST.md](docs/FRONTEND_FUNCTION_LIST.md) | 프론트엔드 컴포넌트 레퍼런스 |
| [FRONTEND_DESIGN_SPEC.md](docs/FRONTEND_DESIGN_SPEC.md) | UI/UX 디자인 명세 |
| [DevelopingRule.md](docs/DevelopingRule.md) | 개발 규칙 및 컨벤션 |
| [API_REFERENCE_BACKEND.md](docs/API_REFERENCE_BACKEND.md) | 백엔드 API 필드 스펙 |
| [API_REFERENCE_FRONTEND.md](docs/API_REFERENCE_FRONTEND.md) | 프론트엔드 TypeScript 인터페이스 |

---

## 라이선스

이 프로젝트는 MIT 라이선스 하에 배포됩니다. 자세한 내용은 [LICENSE](LICENSE) 파일을 참조하세요.

---

## 면책 조항

이 소프트웨어는 **공부 및 포트폴리오 시연 목적**으로 제작되었습니다. 알고리즘 트레이딩은 상당한 금전적 손실 위험이 있으며, 작성자는 본 소프트웨어 사용으로 인한 트레이딩 손실에 대해 책임지지 않습니다.
