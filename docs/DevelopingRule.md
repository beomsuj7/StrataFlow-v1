# DevelopingRule.md -- KIS Trading Platform Constitution

**Version**: 3.18.0 | **Updated**: 2026-05-20  
**Authority**: 이 문서는 프로젝트의 **불변 규칙**이다. 모든 코드 변경(인간/AI)은 이 문서를 법전으로 따른다.

> 프로젝트 아키텍처/비전은 [ULTIMATE_PROJECT_GOAL.md](ULTIMATE_PROJECT_GOAL.md) 참조.
> API 엔드포인트 명세는 [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) 참조.
> 프론트엔드 상세는 [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md) 참조.
> KIS/LS 원본 API 명세: [KIS OpenAPI 공식 포털](https://apiportal.koreainvestment.com/)

---

## 0. Quick Start (로컬 개발)

### 0.1 전체 서비스 실행 (Docker)
```bash
cp .env.example .env       # KIS/LS API 키, DB 비밀번호 등 설정
docker-compose up -d        # 전체 서비스 시작
# 기본 계정 자동 시딩: admin/admin123, trader/trader123, viewer/viewer123
```

### 0.1.1 AI 추천 파이프라인
```bash
./project.sh pipeline run       # AI 추천 파이프라인 수동 실행 (3-10분)
./project.sh pipeline status    # 최신 추천 결과 조회
./project.sh seed-data ohlcv    # OHLCV 데이터 수동 수집
```

> 크롤러 시작 시 뉴스/OHLCV 자동 수집 (180초 간격). 파이프라인은 매일 장 마감 후 자동 실행.

### 0.2 프론트엔드 개발
```bash
cd frontend
npm install
npm run dev                 # http://localhost:3000 (dev), 프록시: :28001
```

### 0.3 백엔드 개발
```bash
pip install -r requirements.txt
cd backend
uvicorn main:app --reload --port 28001
```

### 0.4 테스트
```bash
pytest                              # 전체 테스트
pytest backend/tests/unit/          # 단위 테스트만
cd frontend && npm test             # 프론트엔드 Jest
cd frontend && npx playwright test  # E2E 테스트
```

> 테스트 상세: §4.3 참조.

### 0.5 서비스 포트

| Port | Service | Description |
|------|---------|-------------|
| 30001 | Frontend | Next.js App (Docker) |
| 3000 | Frontend | Next.js Dev Server |
| 28001 | Backend | FastAPI + Swagger UI |
| 28002 | Crawler | 뉴스/시세 수집기 |
| 28003 | TradingBot | 자동 매매 봇 |
| 5432 | PostgreSQL | 메인 DB (TimescaleDB) |
| 6379 | Redis | 캐시/Pub-Sub/Lock |
| 9200 | Elasticsearch | 로그/뉴스 검색/ML 이상 탐지 |
| 15601 | Kibana | ES 시각화/대시보드 |
| 8200 | APM Server | 분산 추적 (Elastic APM) |

### 0.6 프론트엔드 API 호출 패턴
```
Frontend → lib/api/kis.ts (KIS) → Backend /api/v1/kis/* → KIS OpenAPI
Frontend → lib/api/ls.ts (LS)   → Backend /api/v1/ls/*  → LS OpenAPI
Frontend → lib/api/client.ts    → Backend /api/v1/*      → 내부 서비스
```

### 0.7 새 KIS/LS 함수 추가 절차
1. `lib/api/kis.ts` 또는 `lib/api/ls.ts`에 API 함수 추가
2. `lib/hooks/use-kis-queries.ts` 또는 `use-ls-queries.ts`에 React Query hook 추가
3. `kisQueryKeys` 또는 `lsQueryKeys`에 캐시 키 등록
4. 컴포넌트에서 hook import 후 사용

---

## 1. Project Identity -- 핵심 철학

| 원칙 | 설명 |
|------|------|
| **Clean Architecture** | 의존성은 항상 안쪽(Domain)을 향한다. Infrastructure가 Domain을 알되, Domain은 Infrastructure를 모른다. |
| **Microservices Boundary** | 4개 서비스(Backend, Crawler, TradingBot, Frontend)는 **네트워크 경계**로만 통신한다. `import crawler.app.*` 금지. |
| **Shared as Library** | `shared/`는 독립 라이브러리. 어떤 서비스의 `app/` 코드도 import하지 않는다. |
| **Explicit over Implicit** | 암묵적 전역 상태(`global`, `sys.path.insert`) 금지. 모든 의존성은 DI 또는 함수 인자로 전달. |
| **Single Source of Truth** | 하나의 개념은 하나의 파일에서만 정의. Enum/상수/수수료율 중복 정의 금지. |

---

## 2. 폴더별 금지 사항

| 폴더 | 금지 사항 |
|------|----------|
| `domain/` | SQLAlchemy, Redis, HTTP 등 인프라 import 금지. `dataclass`와 표준 라이브러리만 허용. |
| `api/routers/` | 비즈니스 로직 직접 구현 금지. `application/services/` 호출 필수. |
| `features/` | 타 서비스 import 금지 (`crawler.app.*`, `tradingbot.app.*`). `sys.path` 조작 금지. |
| `shared/` | `backend.app.*`, `crawler.app.*`, `tradingbot.app.*` import 금지. |
| `application/` | SQLAlchemy 세션 직접 생성 금지. 리포지토리 인터페이스를 통해서만 데이터 접근. |
| `infrastructure/` | 도메인 로직 구현 금지. 인터페이스 구현과 외부 시스템 연동만 담당. |
| `tests/` | 하위 테스트 파일에서 `client` Fixture 재정의 금지. `conftest.py` 공통 Fixture 사용. |

---

## 3. AI Coding Protocol

### 3.1 Type Hinting

```python
# [OK] 모든 함수에 완전한 타입 힌트
async def place_order(
    self, symbol: str, side: OrderSide, quantity: Decimal, price: Optional[Decimal] = None
) -> OrderResult: ...

# [FAIL] 타입 힌트 누락, Any 사용 (명시적 사유 없이)
```

- 모든 함수 시그니처에 파라미터 타입 + 리턴 타입 필수
- `Any` 사용 시 주석으로 사유 명시
- 금융 금액: 반드시 `Decimal` (`float` 금지)
- Optional: `Optional[T]` 또는 `T | None` 명시

### 3.2 Docstring (Google Style)

```python
# [OK] public 함수/클래스에 필수
async def calculate_commission(self, amount: Decimal, market: MarketCode) -> CommissionBreakdown:
    """매매 수수료를 계산한다.

    Args:
        amount: 거래 금액 (KRW).
        market: 시장 코드 (KOSPI, KOSDAQ).

    Returns:
        CommissionBreakdown: 항목별 수수료 내역.

    Raises:
        ValueError: amount가 0 이하일 경우.
    """
```

- Private 메서드(`_method`): 한 줄 요약만 허용

### 3.3 Anti-Pattern 금지 목록

| # | Anti-Pattern | 대안 |
|---|-------------|------|
| AP-01 | `sys.path.insert()` | `pyproject.toml` pythonpath 또는 패키지 구조 수정 |
| AP-02 | `global` 변수 | DI Container 또는 함수 인자 |
| AP-03 | 모듈 레벨 `settings = Settings()` | `@lru_cache` 팩토리 함수 |
| AP-04 | Router에서 외부 API 직접 호출 | `application/services/`를 통해 호출 |
| AP-05 | `features/`에서 타 서비스 import | `shared/clients/` HTTP 클라이언트 |
| AP-06 | `print()` 디버깅 | `shared.core.logger.get_logger()` |
| AP-07 | 동일 개념 2곳 이상 정의 | `shared/core/constants.py` Single Source |
| AP-08 | `float`로 금액 계산 | `Decimal` |
| AP-09 | `except Exception: pass` | 적절한 예외 발생 |
| AP-10 | 내장 예외 이름 재정의 | 접두어 사용: `DBConnectionError` |
| AP-11 | `.alyac` 파일 커밋 | `.gitignore`에 추가 |
| AP-12 | 파일 600줄 초과 | 모듈 분할 (300줄/파일 목표) |
| AP-13 | Router에서 DB 직접 쿼리 | `application/services/` 경유 |
| AP-14 | Schema에서 Service 타입 re-export | 독립 Pydantic 모델 정의 |
| AP-15 | `datetime.utcnow()` | `datetime.now(timezone.utc)` |
| AP-16 | UseCase에서 DB 저장 누락 | `OrderRepository.create()` + `TransactionalOutbox.add_event()` 원자적 호출 |
| AP-17 | Request 필드 Service 미전달 | 전 레이어 파라미터 매칭 검증 |
| AP-18 | DI 파라미터 기본값 None -> 기능 무효화 | 필수 의존성 명시적 주입 |
| AP-19 | UUID->int ID 타입 불일치 | JWT `user_id`(DB PK)를 직접 사용 |
| AP-20 | Write-only 블랙리스트 | 토큰 디코딩 직후 Redis 검증 필수 |
| AP-21 | DI 팩토리 함수 미반환 | 반드시 `return`/`yield`로 서비스 객체 반환 |
| AP-22 | 퍼센트 조건에 기준가 누락 | `reference_price` 필수, `(Δ/ref)×100 ≥ target%` |
| AP-23 | fire-and-forget 비동기 영속화 | 큐 수집 -> `flush_persistence()` 순차 실행 |
| AP-24 | Repository 인라인 매핑 ≠ 중앙 Mapper | 중앙 Mapper와 동일 필드명/enum 변환 사용 |
| AP-25 | Trade Marker profit에 주문 지정가 사용 | BUY fill 가중평균 cost basis로 계산 |
| AP-26 | 주문 취소 시 reserved_cash 미반환 | `release_reserved_cash(reserved_cash_amount)` 필수 |
| AP-27 | Position sync 시 broker 가격 폐기 | `current_price`, `average_price` 동기화 |
| AP-28 | `Depends(RequireRead)` 괄호 누락 | `Depends(RequireRead())` -- AST 정적 분석 자동 탐지 |
| AP-29 | 취소 시 수수료/슬립 현금 누수 | `order.reserved_cash_amount` 저장 -> 정확 릴리스 |
| AP-30 | AccountSync가 reserved_cash 파괴 | `available_cash = max(0, external - reserved)` |
| AP-31 | 서비스 반환 후 동일 객체로 중복확인 | `tuple[Entity, bool]` 반환으로 명시적 전달 |

---

## 4. Tech Standards

### 4.1 버전 고정

| Category | Package | Version |
|----------|---------|---------|
| Runtime | Python | `>=3.11` |
| Web Framework | FastAPI | `>=0.109, <1.0` |
| ORM | SQLAlchemy | `>=2.0, <3.0` (async only) |
| Validation | Pydantic | `>=2.5, <3.0` |
| Frontend | Next.js | `16.x` |

### 4.2 라이브러리 단일화

| 기능 | 선택 | 금지 |
|------|------|------|
| HTTP Client | `httpx` | `requests`, `aiohttp` |
| JSON 직렬화 | `orjson` | 표준 `json` |
| Logging | `structlog` | `loguru`, `python-json-logger` |
| Validation | `pydantic` v2 | `marshmallow` |
| Scheduler | `apscheduler` | `schedule` |
| Browser | `playwright` | `selenium` |
| DI | `@lru_cache` + `Depends` | `dependency-injector` |

### 4.3 테스트 규칙

#### 4.3.1 기본 규칙

| 규칙 | 상세 |
|------|------|
| pytest 설정 | `pytest.ini` (루트) 단일 파일만 사용 |
| Fixture | `conftest.py`에서만 정의. 테스트 파일 내 재정의 금지 |
| 마커 | `unit`, `integration`, `e2e`, `slow`, `asyncio`, `performance`, `security`, `load_test`, `stress_test`, `spike_test`, `property`, `snapshot`, `requires_infra`, `priority` (P0-P4) |
| 파일 크기 | 테스트 파일 1개당 500줄 이내 |
| 네이밍 | `test_{기능}_{시나리오}.py` |

#### 4.3.2 테스트 디렉토리 구조

```
StrataFlow/                               총 4,606 Python 테스트
├── pytest.ini                ← 루트 설정 (단일 파일)
├── conftest.py               ← 루트 conftest (환경변수)
│
├── backend/tests/                         2,914 tests
│   ├── conftest.py           ← --run-infra, client/db_session fixture
│   ├── api/                  ← API 라우터 테스트 (239)
│   ├── unit/                 ← 유닛 테스트 (2,398)
│   ├── integration/          ← 통합 테스트 (122)
│   ├── e2e/                  ← E2E 테스트 (65)
│   ├── security/             ← 보안 테스트 (22)
│   ├── property/             ← Property 기반 (32)
│   ├── snapshot/             ← API 스냅샷 (17)
│   ├── load/                 ← 부하/스트레스 (10)
│   └── structure/            ← 구조 검증 (9)
│
├── crawler/tests/            ← Crawler 테스트 (420)
├── shared/tests/             ← Shared 라이브러리 (629)
├── tradingbot/tests/         ← TradingBot (643)
│
├── frontend/
│   └── e2e/                  ← Playwright E2E (27 spec)
│
└── infra_tests/              ← 인프라 테스트 (pytest.ini 외)
```

#### 4.3.3 테스트 실행 방법

**통합 러너 (`scripts/run_tests.py`)** 가 Python + Frontend 모든 테스트의 단일 진입점이다.

```bash
python scripts/run_tests.py                  # Python 로컬 전체
python scripts/run_tests.py --all            # Python + Frontend 전체
python scripts/run_tests.py --infra          # Docker 인프라 포함
python scripts/run_tests.py -c unit          # 카테고리별
python scripts/run_tests.py -c frontend-e2e  # Frontend Playwright (Docker 필요)
python scripts/run_tests.py -s backend       # 서비스별
python scripts/run_tests.py --list           # 카테고리 목록
```

#### 추천 실행 순서

**로컬 개발 (빠른 피드백)**:
```bash
python scripts/run_tests.py -c unit        # 1. 유닛 먼저
python scripts/run_tests.py -s backend     # 2. Backend 전체
python scripts/run_tests.py                # 3. Python 로컬 전체
```

**배포 전 검증 (Docker)**:
```bash
docker-compose up -d                       # 1. 인프라 시작
python scripts/run_tests.py --all --infra  # 2. 전부 실행
```

> `@pytest.mark.requires_infra` 마커가 붙은 테스트는 `--infra` 없으면 **자동 스킵**.

#### 4.3.4 테스트 카테고리별 역할

| 카테고리 | 역할 | 인프라 | 작성 위치 |
|---------|------|--------|----------|
| `unit` | 도메인/서비스 순수 로직 검증. 외부 의존성 없음. | 불필요 | `backend/tests/unit/` |
| `api` | API 라우터 입출력 검증. `httpx.AsyncClient` + ASGITransport. | 불필요 | `backend/tests/api/` |
| `integration` | 서비스 간 통합, DB 연동 (SQLite in-memory mock). | 불필요 | `backend/tests/integration/` |
| `e2e` | 전체 워크플로우 검증. 인프라 필요 시 `@pytest.mark.requires_infra` 필수. | 부분 | `backend/tests/e2e/` |
| `security` | 입력 검증, Rate Limit, Secrets 관리. | 불필요 | `backend/tests/security/` |
| `property` | Hypothesis 기반 불변 속성 검증. | 불필요 | `backend/tests/property/` |
| `snapshot` | API 응답 형식 스냅샷 비교. | 불필요 | `backend/tests/snapshot/` |
| `load` | 동시성, 부하, 스트레스. | **필요** | `backend/tests/load/` |
| `structure` | 프로젝트 구조/import 규칙 위반 탐지. | 불필요 | `backend/tests/structure/` |

#### 4.3.5 테스트 작성 규칙

```python
# [OK] 올바른 테스트 구조
import pytest
from decimal import Decimal

class TestOrderValidation:
    """주문 검증 테스트."""

    def test_reject_negative_quantity(self):
        """음수 수량 주문은 거부한다."""
        with pytest.raises(ValueError, match="수량"):
            validate_order(quantity=Decimal("-1"))

    @pytest.mark.asyncio
    async def test_place_order_success(self, authenticated_client):
        """정상 주문이 성공한다."""
        response = await authenticated_client.post(
            "/api/v1/orders",
            json={"symbol": "005930", "side": "buy", "quantity": 10},
        )
        assert response.status_code == 200
```

| 규칙 | 상세 |
|------|------|
| 파일 네이밍 | `test_{기능}_{시나리오}.py` (예: `test_order_validation.py`) |
| 클래스 네이밍 | `Test{기능}` (예: `TestOrderValidation`) |
| 함수 네이밍 | `test_{행위}_{조건/결과}` (예: `test_reject_negative_quantity`) |
| Docstring | 각 테스트 함수에 한 줄 설명 필수 |
| 파일 크기 | 500줄 이내. 초과 시 분할 |
| Fixture | `conftest.py`에서만 정의. 테스트 파일 내 재정의 금지 |
| Fixture 사용 | `client`, `authenticated_client`, `db_session` 등 conftest 공통 사용 |
| 마커 | 인프라 필요 시 `@pytest.mark.requires_infra` 필수 |
| Import | 표준lib → 서드파티 → shared → 내부 (§4.5 import 규칙 동일) |
| Assert | 명확한 메시지 포함 권장. `assert x == y, f"expected {y}, got {x}"` |
| Mock | 외부 API, DB는 mock/patch. 도메인 로직은 mock 최소화. |
| 금액 | `Decimal` 사용 (AP-08). `float` 비교 금지. |

#### 4.3.6 Fixture 안내

| Fixture | Scope | 위치 | 설명 |
|---------|-------|------|------|
| 환경변수 설정 | session | `conftest.py` (루트) | `ENVIRONMENT=test`, mock API 키 |
| `client` | function | `backend/tests/conftest.py` | `httpx.AsyncClient` + ASGITransport (서버 불필요) |
| `authenticated_client` | function | `backend/tests/conftest.py` | JWT 인증 포함 클라이언트 |
| `auth_headers` | function | `backend/tests/conftest.py` | JWT 헤더 딕셔너리 |
| `db_session` | function | `backend/tests/conftest.py` | SQLite in-memory (SAVEPOINT 자동 롤백) |

#### 4.3.7 새 테스트 추가 절차

1. 해당 카테고리 디렉토리에 `test_{기능}_{시나리오}.py` 생성
2. 인프라 필요 시 `pytestmark = [pytest.mark.requires_infra]` 추가
3. conftest.py 공통 Fixture 사용 (client, db_session 등)
4. `python scripts/run_tests.py -c {카테고리}` 로 실행 확인
5. 커밋 전 `python scripts/run_tests.py` 로컬 전체 통과 확인

#### 4.3.8 Frontend 테스트 규칙

| 규칙 | 상세 |
|------|------|
| E2E 도구 | Playwright 필수 (Selenium 금지) |
| E2E 위치 | `frontend/e2e/*.spec.ts` |
| E2E 네이밍 | `{기능}-flow.spec.ts` (예: `order-lifecycle.spec.ts`) |
| 커버리지 목표 | branches/functions/lines/statements 80%+ |
| E2E 필수 조건 | Frontend(`:30001`) + Backend(`:28001`) 서버 실행 중 |

### 4.4 DB 마이그레이션

| 규칙 | 상세 |
|------|------|
| 도구 | Alembic 필수 |
| 참조 스키마 | `infra/postgres/schema.sql` 유일 |
| 수동 SQL | 직접 `CREATE TABLE` 금지 |

### 4.5 Import 규칙

```python
# [OK] 순서: 1. 표준 라이브러리 -> 2. 서드파티 -> 3. shared -> 4. 같은 서비스 내부
from decimal import Decimal
from fastapi import APIRouter, Depends
from shared.core.config import settings
from app.application.services.trading_service import TradingService

# [FAIL] 서비스 간 직접 import
from crawler.app.collectors.news_vectorizer import NewsVectorizer  # 금지!
```

---

## 5. Naming Convention

### Python
| 대상 | 규칙 | 예시 |
|------|------|------|
| 파일 | `snake_case.py` | `trading_service.py` |
| 클래스 | `PascalCase` | `TradingService` |
| 함수 | `snake_case` | `place_order()` |
| 상수 | `UPPER_SNAKE` | `MAX_ORDER_QUANTITY` |
| DB 모델 | `PascalCase` + `Model` | `OrderModel` |
| 도메인 엔티티 | `PascalCase` (접미사 없음) | `Order` |
| Pydantic | `PascalCase` + `Request`/`Response` | `PlaceOrderRequest` |

### TypeScript
| 대상 | 규칙 | 예시 |
|------|------|------|
| 컴포넌트 | `PascalCase.tsx` | `OrderBook.tsx` |
| 훅 | `use` + `PascalCase` | `useWebSocket.ts` |
| API | `camelCase.ts` | `tradingApi.ts` |
| 타입 | `PascalCase` | `OrderResponse` |

---

## 6. Commit & Branch Convention

### Branch
```
main -> develop -> feature/{name} / fix/{issue} / refactor/{target} / hotfix/{desc}
```

### Commit (Conventional Commits)
```
feat(trading): 지정가 주문 부분 체결 처리 추가
fix(auth): JWT 토큰 갱신 시 race condition 해결
refactor(cache): Redis 캐시 래퍼 단일화
test(order): 잔고 부족 시 주문 거부 테스트 추가
docs(rule): DevelopingRule.md Anti-Pattern 갱신
```

---

## 7. Configuration

### 환경변수 접두어
| Prefix | 용도 | 예시 |
|--------|------|------|
| `KIS_` | KIS API | `KIS_APP_KEY` |
| `DB_` | 데이터베이스 | `DB_HOST` |
| `REDIS_` | Redis | `REDIS_HOST` |
| `JWT_` | 인증/보안 | `JWT_SECRET_KEY` |
| `LLM_` | AI/LLM | `LLM_OPENAI_KEY` |

### 환경설정 관리 원칙
- **SINGLE SOURCE OF TRUTH**: 루트 `.env` / `.env.example`
- Production: `.env` 사용 / Development: `.env.example` fallback
- `Pydantic BaseSettings`: `env_file = [".env", ".env.example"]`
- Docker Secrets 사용 금지, 별도 비밀 값 파일 생성 금지
- 새 환경변수 추가 시 `.env.example` 동기 필수

---

## 8. Error Handling

### 예외 계층
```
TradingPlatformError (base)
├-- ConfigurationError
├-- DomainError
|   ├-- ValidationError, InsufficientFundsError, PositionNotFoundError, ...
├-- APIError
|   ├-- KISAPIError, AuthenticationError, RateLimitError, ...
├-- DatabaseError
|   ├-- DBConnectionError, RecordNotFoundError, ...
├-- CacheError
├-- StrategyError
├-- DataError
└-- PlatformSystemError
    ├-- CircuitBreakerOpenError, ServiceUnavailableError
```

### 에러 처리 규칙
| 계층 | 규칙 |
|------|------|
| Router | 예외를 잡지 않는다. 전역 핸들러가 처리. |
| Service | 도메인 예외를 발생시킨다. |
| Infrastructure | 외부 에러를 도메인 예외로 변환한다. |
| Domain | `TradingPlatformError` 서브클래스만 raise. |

---

## 9. Security Rules

| 규칙 | 상세 |
|------|------|
| 비밀정보 | `.env` 파일로만 관리. 코드 하드코딩 금지. |
| JWT | Access Token 30분, Refresh Token 7일 |
| CORS | 프로덕션에서 `allow_origins=["*"]` 금지 |
| SQL Injection | Raw SQL 금지. SQLAlchemy ORM 또는 `text()` 바인딩 |
| Rate Limit | 사용자당 100 req/min. KIS API 20 req/sec |
| Idempotency | 주문 API `Idempotency-Key` 헤더 필수. Redis 24hr |
| 입력 검증 | Pydantic 모델로 모든 입력 검증 |

---

## 10. AI Context Boundary

| 작업 범위 | 참조 디렉토리 | 건드리지 않을 디렉토리 |
|----------|-------------|----------------------|
| Backend API | `backend/app/api/`, `backend/app/application/` | `crawler/`, `tradingbot/`, `frontend/` |
| 비즈니스 로직 | `backend/app/domain/`, `backend/app/application/services/` | `backend/app/infrastructure/` |
| DB 스키마 | `shared/database/models/`, `alembic/`, `infra/postgres/` | `backend/app/domain/` |
| KIS API | `shared/clients/kis/` | `backend/app/api/routers/` |
| 전략 | `shared/strategies/`, `tradingbot/app/strategies/` | `backend/app/` |
| 크롤러 | `crawler/app/collectors/`, `crawler/app/pipeline/` | `backend/`, `tradingbot/` |
| 프론트엔드 | `frontend/src/` | `backend/`, `shared/` |
| 테스트 | `{서비스}/tests/`, `conftest.py` | 프로덕션 코드 |
| shared 수정 | `shared/` | 영향 범위 모든 서비스 테스트 재실행 필수 |

---

## 11. 문서 동기화 규칙

| 문서 | 갱신 기준 | SSOT 역할 |
|------|----------|-----------|
| `ULTIMATE_PROJECT_GOAL.md` | 아키텍처, 기술 스택, 핵심 기능, 모듈 구조, 데이터 플로우 변경 시 | 아키텍처 비전 |
| `API_FUNCTION_LIST.md` | 엔드포인트 추가/삭제/변경 시 | **엔드포인트 수/라우터 수** |
| `API_REFERENCE_BACKEND.md` | API 필드 타입 변경 시 | 백엔드 Request/Response 필드 명세 |
| `API_REFERENCE_FRONTEND.md` | TypeScript 인터페이스 변경 시 | 프론트엔드 타입 필드 명세 |
| `FRONTEND_FUNCTION_LIST.md` | 페이지/컴포넌트/API 연동 변경 시 | **Hook 수/컴포넌트 수/스토어 구조** |
| `FRONTEND_DESIGN_SPEC.md` | 탭 구조, 레이아웃, API Hook 매핑 변경 시 | UI 레이아웃/탭 매핑 상세 |
| `DevelopingRule.md` | 규칙 변경 시에만. 수정 이유를 커밋 메시지에 명시. | 프로젝트 불변 규칙 |

**수치 SSOT 규칙**: 동일 수치(엔드포인트 수, Hook 수 등)가 여러 문서에 반복될 경우, SSOT 문서를 먼저 갱신하고 나머지 문서는 SSOT 문서를 참조하여 동기화한다.

**코드 변경 시 문서 미갱신 -> 리뷰 거부.**

---

## 12. Frontend Architecture Rules -- API 훅 & 상태 관리

### 12.1 Single Source of Truth: React Query Hooks

**모든 API 호출은 `frontend/src/lib/hooks/` 디렉토리의 도메인별 훅 파일을 통해서만 수행한다.**

> `use-queries.ts`는 barrel re-export 파일로, 모든 도메인별 훅을 통합 export한다.
> 도메인별 파일: `use-trading-queries.ts`, `use-stock-queries.ts`, `use-market-queries.ts`, `use-intelligence-queries.ts`, `use-portfolio-queries.ts`, `use-social-queries.ts`, `use-strategy-queries.ts`, `use-system-queries.ts`, `use-prediction-queries.ts` (총 13 파일)

```typescript
// [OK] 페이지/컴포넌트에서 중앙화된 훅 사용 (barrel import)
import { useBotStatus, usePositions, useLatestNews } from '@/lib/hooks/use-queries';

// [OK] 도메인별 직접 import도 허용
import { useAccountBalance } from '@/lib/hooks/use-trading-queries';

// [FAIL] 컴포넌트/페이지에서 API 클라이언트 직접 import
import { botApi } from '@/lib/api/client';       // 금지!
import { botApi } from '@/lib/api/bot';           // 금지!
import { crawlerApi } from '@/lib/api/crawler';   // 금지!
```

| # | Anti-Pattern | 대안 |
|---|-------------|------|
| FE-01 | `app/`, `components/`에서 `@/lib/api/*` 직접 import | `use-queries.ts` 훅 사용 |
| FE-02 | 컴포넌트 내 `useQuery({ queryKey, queryFn })` 인라인 정의 | 해당 도메인 훅 파일에 훅 추가 후 import |
| FE-03 | 동일 API를 여러 파일에서 별도 `useQuery`로 호출 | 기존 훅 재사용 (`useBotStatus`, `usePositions` 등) |
| FE-04 | `queryKey` 문자열 하드코딩 | `queryKeys.*` 팩토리 사용 |
| FE-05 | `useMutation` 인라인 정의 (3곳 이상 사용) | 해당 도메인 훅 파일에 mutation 훅 추가 |
| FE-06 | JSX에서 `{obj.symbol}` 또는 `{symbol}` 직접 렌더링 | `formatStockLabel(name, symbol)` 필수. 종목명 없는 경우 `useStockNames(symbols)` 훅으로 resolve. aria-label에서도 동일 적용. **종목코드만 단독 표시 절대 금지.** |

### 12.2 API 클라이언트 Import 허용 범위

| 디렉토리 | `@/lib/api/*` import | 설명 |
|----------|---------------------|------|
| `lib/hooks/` | **허용** | 훅 내부에서 API 클라이언트 호출 |
| `lib/api/` | **허용** | API 모듈 간 참조 |
| `stores/` | **허용** | 스토어 액션 내부 |
| `components/providers/` | **허용** | Provider에서 API 초기화 |
| `app/` (pages) | **금지** | `use-queries.ts` 훅으로 대체 |
| `components/` (UI) | **금지** | `use-queries.ts` 훅으로 대체 |

### 12.3 Zustand Store 규칙

| 규칙 | 상세 |
|------|------|
| 단일 개념 단일 스토어 | 같은 데이터를 여러 스토어에 저장 금지. `accountNumber`는 `user-settings-store`만 사용. |
| 스토어 → 백엔드 동기화 | `PreferencesSyncBridge`가 백엔드 preferences → Zustand 동기화 담당. 컴포넌트에서 직접 동기화 금지. |
| 접속 상태 | `connection-store`의 `useServiceStatus()` 사용. WebSocket `onopen` 직접 사용 금지. |
| 하이드레이션 | 모든 스토어 `skipHydration: true`. `StoreHydration` 컴포넌트에서 일괄 하이드레이션. |

### 12.4 React Query 가드 패턴

계좌번호 등 필수 데이터가 없으면 쿼리 비활성화:

```typescript
// [OK] enabled 가드 사용
export function useAccountBalance(options?: QueryOpts<AccountBalanceResponse>) {
  const accountNumber = useUserSettingsStore(s => s.accountNumber);
  return useQuery({
    queryKey: queryKeys.accountBalance(),
    queryFn: () => accountApi.getBalance(),
    enabled: !!accountNumber,  // 계좌번호 없으면 호출 안함
    ...options,
  });
}

// [FAIL] 가드 없이 무조건 호출
export function useAccountBalance() {
  return useQuery({
    queryKey: queryKeys.accountBalance(),
    queryFn: () => accountApi.getBalance(), // 계좌번호 없어도 호출 -> 에러!
  });
}
```

### 12.5 새 API 연동 추가 절차

1. `frontend/src/lib/api/client.ts` (또는 `bot.ts`, `crawler.ts`)에 API 함수 추가
2. `frontend/src/lib/hooks/query-keys.ts`에 `queryKeys` 팩토리 추가
3. 해당 도메인 훅 파일(예: `use-trading-queries.ts`)에 `useXxx()` 훅 추가
4. `use-queries.ts` barrel에서 자동 re-export 확인
5. 페이지/컴포넌트에서 훅 import하여 사용
6. **절대 2~4을 건너뛰고 5에서 직접 API 호출하지 않는다.**

---

*이 문서는 프로젝트의 지속 가능성을 위한 불변 규칙이다. 예외가 필요한 경우 이 문서를 먼저 수정하고, 수정 이력을 커밋 메시지에 명시한다.*
