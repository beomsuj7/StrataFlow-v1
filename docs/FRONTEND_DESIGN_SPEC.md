# Frontend 상세 설계도 — KIS Trading Platform

**Version**: 3.17.0 | **Framework**: Next.js 16.2 (App Router) | **Updated**: 2026-05-06

> 이 문서는 전체 프론트엔드의 레이아웃, 탭 구조, 컴포넌트 구성, API 연동을 상세히 기술합니다.
> API 엔드포인트 명세: [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md)
> 프론트엔드 아키텍처 요약: [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md)

---

## 목차

1. [전역 레이아웃](#1-전역-레이아웃)
2. [Provider 스택](#2-provider-스택)
3. [네비게이션 구조](#3-네비게이션-구조)
4. [테마 시스템](#4-테마-시스템)
5. [페이지별 상세 설계](#5-페이지별-상세-설계)
   - [5.1 Dashboard](#51-dashboard)
   - [5.2 Terminal](#52-terminal-가장-복잡)
   - [5.3 Intelligence](#53-intelligence)
   - [5.4 Market](#54-market)
   - [5.5 Portfolio](#55-portfolio)
   - [5.6 Strategy](#56-strategy)
   - [5.7 Recommendations](#57-recommendations)
   - [5.8 Prediction](#58-prediction)
   - [5.9 Settings](#59-settings)
   - [5.10 인증 페이지](#510-인증-페이지)
   - [5.11 Admin](#511-admin)
   - [5.12 Status Page](#512-status-page)
   - [5.13 Bot Page](#513-bot-page-standalone)
   - [5.14 Journal Page](#514-journal-page-standalone)
   - [5.15 Paper Trading Page](#515-paper-trading-page-standalone)
   - [5.16 Rebalance Page](#516-rebalance-page-standalone)
   - [5.17 Reports Page](#517-reports-page-standalone)
   - [5.18 에러/로딩 페이지](#518-에러로딩-페이지)
6. [리다이렉트 라우트](#6-리다이렉트-라우트)
7. [WebSocket 연동](#7-websocket-연동)
8. [상태 관리 (Zustand)](#8-상태-관리-zustand)
9. [React Query 설정](#9-react-query-설정)
10. [API 연동 매트릭스](#10-api-연동-매트릭스)
11. [Backend API 상세 활용 매핑](#11-backend-api-상세-활용-매핑)
12. [KIS API 상세 활용 매핑](#12-kis-api-상세-활용-매핑)
13. [LS API 상세 활용 매핑](#13-ls-api-상세-활용-매핑)
14. [페이지별 API 의존관계 상세](#14-페이지별-api-의존관계-상세)
15. [인증 & 에러 처리 패턴](#15-인증--에러-처리-패턴)
16. [재사용 UI 패턴](#16-재사용-ui-패턴)
17. [연결 모니터링 아키텍처](#17-연결-모니터링-아키텍처)
18. [프론트엔드 코어 정책 및 최적화 명세](#18-프론트엔드-코어-정책-및-최적화-명세)

---

## 1. 전역 레이아웃

### 레이아웃 계층 구조

```
<html lang="ko">
  <body class={inter.className}>
    <Providers>                          ← QueryClient + Theme + Socket + ...
      <AppLayout>                        ← Auth hydration + layout orchestration
        ├── [인증 페이지] → 풀스크린 그래디언트
        └── [보호 페이지]
            ├── Sidebar (좌측 고정, w-64 / w-16 축소)
            ├── GlobalNotificationBridge
            └── Main Content Wrapper
                ├── Topbar (상단 고정)
                ├── ConnectionStatusBanner
                └── <main>
                    └── ErrorBoundary + Suspense
                        └── {children}
```

### 데스크톱 vs 모바일

| 구분 | 데스크톱 | 모바일 |
|------|----------|--------|
| Sidebar | 좌측 고정 (w-64, 축소 시 w-16) | 오버레이 드로어 |
| Topbar | 높이 h-16, Sidebar 오프셋 | 높이 h-14, 풀 와이드 |
| 하단 nav | 없음 | 4+1 아이콘 바 (Dashboard/Terminal/Intelligence/Strategy/전체) |
| Command Palette | Ctrl+K 트리거 | 없음 |

### 글로벌 키보드 단축키

| 단축키 | 동작 |
|--------|------|
| `Ctrl+K` / `Cmd+K` | Command Palette 열기 |
| 테마 순환 | Light → Dark → Bloomberg |

---

## 2. Provider 스택

`frontend/src/app/providers.tsx`에서 아래 순서로 중첩:

```
QueryClientProvider          ← React Query (서버 상태 캐시)
  └─ ThemeProvider           ← next-themes (기본: dark, system 감지 비활성)
      └─ DensityProvider     ← compact | normal | comfortable (기본: compact)
          └─ I18nProvider    ← 국제화 (한국어)
              └─ SocketProvider  ← WebSocket 초기화
                  ├─ ConnectionMonitorBridge
                  ├─ RealtimeStoreBridge
                  ├─ StoreHydration
                  ├─ PreferencesSyncBridge
                  ├─ WebVitalsInitializer
                  └─ PerformanceMonitor
```

---

## 3. 네비게이션 구조

### 3.1 Sidebar

**헤더**: "KIS Pro" 로고 + 축소 토글
**사용자 배지**: `{username} · {roleName}` + 역할별 색상

| 역할 | 한국어명 | 색상 | 아이콘 |
|------|---------|------|--------|
| admin | 관리자 | Red (`bg-red-500/15`) | ShieldCheck |
| trader | 트레이더 | Blue (`bg-blue-500/15`) | Shield |
| viewer | 뷰어 | Gray (`gray-500/15`) | Eye |

**네비게이션 카테고리** (scope 기반 필터링):

| 카테고리 | 항목 | 아이콘 |
|----------|------|--------|
| dashboard | Dashboard | LayoutDashboard |
| trading | Terminal, Positions | TrendingUp |
| research | Intelligence, Scanner | Sparkles |
| algo | Strategy | FlaskConical |
| system | Settings, Analytics | Settings |

**하단 상태 표시** (3열 그리드):

| 표시 | 아이콘 | 상태 기준 |
|------|--------|-----------|
| WebSocket | Wifi/WifiOff | 연결 상태 (녹/적) |
| 장 상태 | Clock | KST 기준 (녹: 9:00-15:30, 황: 8:30-9:00, 회: 폐장) |
| API 상태 | 점멸 점 | 헬스체크 (녹/적/황) |

### 3.2 Topbar

```
┌─────────────────────────────────────────────────────────────┐
│ [☰] 페이지 제목 > 브레드크럼     │ 모드토글 PnL 검색 🌙 🔔 │
└─────────────────────────────────────────────────────────────┘
```

| 영역 | 데스크톱 | 모바일 |
|------|----------|--------|
| 좌측 | 페이지 제목(2xl) + 브레드크럼 | [☰] + 제목(xl) |
| 우측 | TradingModeToggle + PnL 테이블 + 검색 + 테마 + 알림 | PnL 배지 + 테마 + 알림 |

**포트폴리오 요약 (Topbar 우측)**:
- 데스크톱: `총 자산: ₩X,XXX,XXX` / `오늘 P&L: ₩+X,XXX (+X.XX%)`
- 모바일: `+X.XX%` 배지만

### 3.3 Command Palette (`Ctrl+K`)

| 그룹 | 내용 | 동작 |
|------|------|------|
| 종목 검색 | Debounced (300ms) `stockApi.search()` | `setSelectedSymbol` → `/terminal` |
| 탐색 | Dashboard, Terminal, Intelligence, Strategy, Portfolio, Settings | 네비게이션 |
| 작업 | 봇 시작/중지, 데이터 새로고침, 긴급 정지 | 뮤테이션 + 토스트 |

**긴급 정지**: 확인 다이얼로그 → 봇 중지 + 미체결 주문 일괄 취소

---

## 4. 테마 시스템

### CSS 변수 기반 3개 테마

| 테마 | 배경 | 전경 | Primary |
|------|------|------|---------|
| Light | White | Dark gray | `#3B82F6` (Blue) |
| Dark | `#0F172A` (Very dark) | Light gray | `#60A5FA` (Light blue) |
| Bloomberg | Black | `#FCD34D` (Orange) | Orange |

### 밀도 모드

| 모드 | spacing-unit | table-row-height |
|------|-------------|-----------------|
| compact | 0.5rem | 2rem |
| normal | 0.625rem | 2.25rem |
| comfortable | 0.75rem | 2.5rem |

### 차트 색상 스킴

| 스킴 | 설명 | 용도 |
|------|------|------|
| `default` | 기본 색상 (빨강/초록/파랑) | 일반 사용 |
| `colorblind` | 색맹 친화적 팔레트 (오렌지/파랑) | 색각 이상 사용자 |
| `monochrome` | 단색 그레이스케일 | 인쇄/프레젠테이션 |

### 타이포그래피

| 설정 | 범위 | 기본값 | Store 필드 |
|------|------|--------|-----------|
| 글꼴 크기 | 12px ~ 20px | 14px | `fontSize` |

### 접근성 (Accessibility)

| 설정 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| 모션 감소 | boolean | false | CSS 애니메이션/트랜지션 비활성화 (`prefers-reduced-motion` 연동) |
| 고대비 | boolean | false | 대비율 강화 모드 (WCAG AAA 준수) |

### 차트 기본값

| 설정 | 타입 | 기본값 | 설명 |
|------|------|--------|------|
| 그리드 라인 | boolean | true | 차트 배경 그리드 표시 |
| 크로스헤어 | boolean | true | 마우스 추적 십자선 |
| 거래량 | boolean | true | 하단 거래량 막대 표시 |

### Store 구조 (`useThemeStore`)

```typescript
{
  theme: 'light' | 'dark' | 'bloomberg',
  density: 'compact' | 'normal' | 'comfortable',
  chartColorScheme: 'default' | 'colorblind' | 'monochrome',
  fontSize: number,          // 12-20
  reduceMotion: boolean,
  highContrast: boolean,
  chartDefaults: {
    gridLines: boolean,
    crosshair: boolean,
    volume: boolean,
  }
}
// Persistence: localStorage key 'theme-settings'
// Actions: setTheme, setDensity, setChartColorScheme, setFontSize, setReduceMotion, setHighContrast, setChartDefaults
// Side effects: applyTheme → document class 변경, applyDensity, applyFontSize, applyReduceMotion
```

### 글로벌 키보드 단축키

| 단축키 | 동작 | 설명 |
|--------|------|------|
| `Ctrl+K` / `Cmd+K` | CommandPalette 열기 | 종목 검색 + 페이지 이동 |
| 테마 순환 | Light → Dark → Bloomberg → Light | ThemeSettingsPanel 내 |

### ARIA 접근성 패턴

| 요소 | ARIA 속성 | 규칙 |
|------|----------|------|
| 종목 라벨 | `aria-label="삼성전자(005930)"` | FE-06 규칙 준수, `formatStockLabel` 사용 |
| 매수/매도 버튼 | `aria-label="삼성전자(005930) 매수"` | 종목명 + 행동 포함 |
| 모달/다이얼로그 | `role="dialog"`, `aria-modal="true"` | 포커스 트랩 포함 |
| 탭 네비게이션 | `role="tablist"`, `role="tab"`, `aria-selected` | Radix UI Tabs 기반 |
| 로딩 상태 | `aria-busy="true"`, `aria-live="polite"` | 스크린 리더 알림 |
| 토스트 알림 | `role="alert"`, `aria-live="assertive"` | 즉시 읽어줌 |

---

## 5. 페이지별 상세 설계

### 5.1 Dashboard

**경로**: `/dashboard` | **구조**: 단일 페이지 (탭 없음)

#### 레이아웃

```
┌────────────────────────────────────────────────────────────────┐
│ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐                   │
│ │총 자산  │ │오늘P&L │ │가용 현금│ │ 승률   │ ← 4열 StatCard    │
│ │₩XXX만  │ │+₩XXX  │ │₩XXX만  │ │ XX.X%  │                   │
│ │sparkline│ │ +X.X% │ │vs 전체%│ │W:L R:R │                   │
│ └────────┘ └────────┘ └────────┘ └────────┘                   │
├──────────────────────────────────┬─────────────────────────────┤
│  Equity Curve (30일)             │  Portfolio Heatmap           │
│  30-day sparkline 영역차트        │  보유종목 비중/수익률 색상     │
│  ₩ 스케일 좌측, % 우측           │  크기=비중, 색=수익률         │
├──────────────────────────────────┼─────────────────────────────┤
│  FavoritesWidget                 │  TopMovers                   │
│  관심종목 미니 시세 카드           │  상위 상승/하락 종목 5개       │
├──────────────────────────────────┼─────────────────────────────┤
│  MarketOverview (지수+감성)       │  Quick Actions               │
│  KOSPI/KOSDAQ 미니차트            │  주문, 스캔, 봇, 리밸런싱     │
├──────────────────────────────────┴─────────────────────────────┤
│  ⚠ 관리종목 겹침 경고 배너 (managed ∩ positions)               │
│  ⚠ 투자경고 겹침 경고 배너 (warning ∩ positions)               │
├────────────────────────────────────────────────────────────────┤
│  OnboardingGuide (조건부)                                       │
│  표시조건: !hasBalance || !hasPositions || !hasStrategies/Orders │
│  체크리스트: 계좌연동→관심종목→전략설정→주문실행                    │
└────────────────────────────────────────────────────────────────┘
```

#### StatCard 상세

| 카드 | 값 | 소스 | 보조 표시 |
|------|-----|------|-----------|
| 총 자산 | `summary.totalValue` | `useUnifiedPositions()` | SparklineChart (equity 30일) |
| 오늘 P&L | `summary.totalPL` | `useUnifiedPositions()` | ₩금액 + 수익률% (녹/빨) |
| 가용 현금 | `summary.availableCash` | `useUnifiedPositions()` | 총 자산 대비 % 비율 |
| 승률 | `wins / (wins+losses) * 100` | `useFilledOrders(200)` | Win:Loss 비율, Risk:Reward ratio |

#### 특이 보호 로직
- `useLsManagedStocks` ∩ 보유종목 → 관리종목으로 편입된 보유종목 경고
- `useLsWarningStocks` ∩ 보유종목 → 투자경고 지정된 보유종목 경고
- 포지션 중 등락률 ≥3% → 포지션 알림 카드 (`setSelectedSymbol` → Terminal 이동)

#### API 연동

| Hook | 소스 | 용도 |
|------|------|------|
| `useUnifiedPositions()` | use-unified-positions | 총 자산, 보유종목, P&L |
| `useEquityCurve(30)` | use-portfolio-queries | 30일 자산 추이 차트 |
| `useFilledOrders(200)` | use-trading-queries | 승률 계산 (최근 200건) |
| `useStrategies()` | use-strategy-queries | 활성 전략 수 |
| `useBotStatus()` | use-strategy-queries | 봇 연결 상태 |
| `useLatestNews(1, 48, 5)` | use-intelligence-queries | 최신 뉴스 5건 |
| `useMarketSentiment()` | use-market-queries | 시장 심리/VIX/공포탐욕 지수 |
| `useKisBalance()` | use-kis-queries | KIS 계좌 잔고 |
| `useKisCcnl()` | use-kis-queries | KIS 체결/취소 내역 |
| `useKisAccountFull()` | use-kis-queries | KIS 전체 계좌 데이터 |
| `useLsManagedStocks()` | use-ls-queries | 관리종목 경고 |
| `useLsWarningStocks()` | use-ls-queries | 투자경고 종목 |
| `useStockNames(symbols)` | use-stock-queries | 종목명 resolve |
| `useOrderHistory(5)` | use-trading-queries | 최근 주문 5건 |

**Store**: `useServiceStatus('websocket')`, `useTradingStore`, `useRealtimeStore`

---

### 5.2 Terminal (가장 복잡)

**경로**: `/terminal` | **구조**: 3단 분할 + Flat 13 Tab (하단/우측)
**Auth**: `<RequireScope scope="trade">` 필수

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────────────┐
│ TerminalTopBar                                                        │
│ [검색: StockSymbolCombobox] 삼성전자(005930) 68,500 +1,200 (+1.78%)  │
│ [TradingModeToggle: 실전/모의] [QuickOrderBar] VolIndex RSI(14)      │
│ 차트 타임프레임: [1m|5m|15m|30m|1h|D|W|M]  지표: [SMA|EMA|BB|RSI|…] │
├──────────────────────────────────────────┬───────────────────────────┤
│   ResizablePanel: SmartChart             │  ResizablePanel: 우측패널  │
│   ┌──────────────────────────────┐       │  ┌─────────────────────┐  │
│   │  캔들차트 + 오버레이          │       │  │[주문|호가|관심|뉴스] │  │
│   │  SMA(20/50), EMA(12/26)     │       │  ├─────────────────────┤  │
│   │  Bollinger(20,2), VWAP      │       │  │ OrderEntryForm      │  │
│   │  Trade Markers (△ buy ▽sell)│       │  │  매수/매도 탭        │  │
│   ├──────────────────────────────┤       │  │  수량, 가격, 유형    │  │
│   │  하부 패널: Volume +         │       │  │  [지정가|시장가|     │  │
│   │  RSI / MACD / Stochastic    │       │  │   조건부|IOC|FOK]   │  │
│   └──────────────────────────────┘       │  │  비용 미리보기      │  │
│                                          │  │  [매수] [매도]      │  │
│   차트 최대화 버튼 (↕ toggle)             │  │---또는---           │  │
│                                          │  │ OrderBookWidget     │  │
│                                          │  │  매도호가 10단      │  │
│                                          │  │  매수호가 10단      │  │
│                                          │  │---또는---           │  │
│                                          │  │ WatchlistPanel      │  │
│                                          │  │  관심종목 그룹 관리  │  │
│                                          │  │---또는---           │  │
│                                          │  │ NewsPanel           │  │
│                                          │  │  실시간 뉴스 24h    │  │
│                                          │  └─────────────────────┘  │
├──────────────────────────────────────────┴───────────────────────────┤
│ 하단 Flat Tab  [▲ 드래그 리사이즈]                                    │
│ ┌────────────────────────────────────────────────────────────────┐   │
│ │ [포지션·주문] [시장] [재무] [투자자] [KIS데이터] [호가]         │   │
│ │ [시간외] [해외] [파생] [채권] [LS터미널] [LS데이터] [AI추천]    │   │
│ ├────────────────────────────────────────────────────────────────┤   │
│ │ ← 선택된 탭 콘텐츠 ─────────────────────────────────────────→ │   │
│ └────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────┘
```

#### 하단 Flat Tab 구조 상세

| Tab | 서브 콘텐츠 | 핵심 컴포넌트 | Lazy |
|----------|-------------|-------------|------|
| **포지션·주문** | 포지션 테이블 + 미체결(PENDING) + 전체 주문내역 | `PositionsTable`, `OpenOrdersTable`, `OrderHistoryPanel` | No |
| **시장** | 3개 서브탭: 상승/하락/거래활발 + 시장개요 | `MarketOverviewPanel` (gainers/losers/active 서브탭) | No |
| **재무** | KIS 일봉, 시간차트, 호가잔량, 체결시간, 체결강도 | `FundamentalsPanel` (KIS 8개 hook 사용) | No |
| **투자자** | 4개 서브탭: 투자자/회원사/프로그램/신용 | `KisInvestorPanel` | No |
| **KIS데이터** | KIS 관심종목 그룹 → 종목 리스트 | `KisInterestPanel` | No |
| **호가** | 매수/매도 호가 10단 + 총잔량 | `OrderBookWidget` | No |
| **시간외** | 시간외 시세 | `KisOvertimePricePanel` | No |
| **해외** | 해외주식 검색, 시세, 잔고, 주문 | `OverseasTradingPanel` + Supplementary | **Yes** |
| **파생** | 선물/옵션 시세, 잔고, 주문 | `DerivativesTradingPanel` + Supplementary | **Yes** |
| **채권** | 채권 시세, 발행정보, 매수/매도 | `BondsTradingPanel` | **Yes** |
| **LS터미널** | LS 심화터미널 (피봇, 틱차트, 분봉) | `LsTerminalEnhanced` | **Yes** |
| **LS데이터** | LS 데이터 패널 (호가, 시세, 투자정보) | `LsDataPanel` | **Yes** |
| **AI추천** | AI 기반 종목 추천 (예측 점수, 신호, 시세) | `AiPicksPanel` (인라인) | No |

#### 우측 패널 탭 (rightTab)

| 탭 ID | 컴포넌트 | 핵심 기능 |
|--------|---------|-----------|
| `order` | `OrderEntryForm` | 매수/매도 폼, 호가유형 선택, 비용 미리보기, AlertDialog 확인 |
| `orderbook` | `OrderBookWidget` | 호가창 (3초 리패치) |
| `watchlist` | Watchlist 그룹 | 조회, 그룹 생성/삭제, 종목 추가/제거 |
| `news` | News List | 24시간 내 최신 20건 (1분 리패치) |

#### 인터랙션 플로우

```
종목 검색 → StockSymbolCombobox → setSelectedSymbol
  → 차트 갱신 (useStockHistory), TopBar 갱신 (useKisQuote)
  → WS 구독 갱신 (useStockPriceStream)

주문 실행 → OrderEntryForm submit
  → AlertDialog 확인 (금액, 수량, 유형)
  → usePlaceOrder.mutate() 또는 useKisOrderCash.mutate()
  → 성공: toast + invalidate orders/balance/positions
  → 실패: error toast

주문 취소 → 미체결 테이블 행 클릭
  → useCancelOrder.mutate(orderId)
  → 성공: invalidate orders/balance

WS 주문 이벤트 → useOrderWebSocket
  → orderCreated/orderFilled/orderCancelled/orderRejected
  → invalidate + addNotification(ui-store)
```

#### 하단 Flat Tab 구조

| Tab | 서브 컨텐츠 | 컴포넌트 |
|----------|-------------|----------|
| 포지션·주문 | 포지션 테이블 + 미체결 + 주문내역 | `PositionsTable`, `OpenOrdersTable`, `OrderHistoryPanel` |
| 시장 | 상승/하락/거래활발 + 시장개요 | `MarketOverviewPanel` (gainers/losers/active 서브탭) |
| 재무 | KIS 일봉/시간차트/호가잔량/체결강도 | `KisFundamentalsSupplementary` |
| 투자자 | 투자자/회원사/프로그램/신용 | `KisInvestorPanel` (4 서브탭) |
| KIS데이터 | KIS 관심종목 그룹/종목 | `KisInterestPanel` |
| 호가 | 호가창 | `OrderBookWidget` |
| 시간외 | 시간외 시세 | `KisOvertimePricePanel` |
| 해외 | 해외주식 패널 (lazy) | `OverseasTradingPanel` + `OverseasSupplementary` |
| 파생 | 파생상품 패널 (lazy) | `DerivativesTradingPanel` + `DerivativesSupplementary` |
| 채권 | 채권 패널 (lazy) | `BondsTradingPanel` |
| LS터미널 | LS 심화 터미널 (lazy) | `LsTerminalEnhanced` |
| LS데이터 | LS 데이터 패널 (lazy) | `LsDataPanel` |

#### API 연동

**데이터 조회 (22 hooks)**:

| Hook | 소스 | 탭/영역 |
|------|------|---------|
| `usePositions()` | trading-queries | 포지션·주문 탭 |
| `useOpenOrders()` | trading-queries | 포지션·주문 탭 |
| `useOrderHistory()` | trading-queries | 포지션·주문 탭 |
| `useUnifiedPositions()` | unified-positions | P&L 통합 |
| `useStockHistory(symbol, tf)` | stock-queries | SmartChart |
| `useStockNames(symbols)` | stock-queries | TerminalTopBar |
| `useMarketStatus()` | market-queries | 장 상태 배지 |
| `useVolatility(symbol)` | market-queries | 변동성 지표 |
| `useOrderBook(symbol)` | stock-queries | 호가창 |
| `useLatestNews(1, 24, 20)` | intelligence-queries | 뉴스 패널 |
| `useWatchlist()` | social-queries | 관심종목 패널 |
| `useWatchlistGroups()` | social-queries | 관심종목 그룹 |
| `useTradeMarkers(symbol)` | strategy-queries | 차트 매매 시그널 |
| `useMarketOverview()` | market-queries | 시장 탭 |
| `useMarketGainers(20, '1d')` | market-queries | 시장 탭 (상승) |
| `useMarketLosers(20, '1d')` | market-queries | 시장 탭 (하락) |
| `useMarketActive(20, '1d')` | market-queries | 시장 탭 (활발) |
| `useMultiTimeframe(symbol)` | market-queries | 멀티타임프레임 |
| `useAddToWatchlist()` | social-queries | 관심종목 추가 |

**KIS API hooks (18 hooks)**:

| Hook | 탭/영역 |
|------|---------|
| `useKisQuote(symbol)` | TopBar 시세 |
| `useKisVolumePower(symbol)` | 재무 탭 |
| `useKisConclusionTime(symbol)` | 재무 탭 |
| `useKisQuoteBalance(symbol)` | 재무 탭 |
| `useKisAsking(symbol)` | 재무 탭 |
| `useKisDaily(symbol)` | 재무 탭 |
| `useKisTimeChart(symbol)` | 재무 탭 |
| `useKisDailyChart(symbol)` | 재무 탭 |
| `useKisQuoteV2(symbol)` | 재무 탭 |
| `useKisOvertimePrice(symbol)` | 시간외 탭 |
| `useKisInvestor(symbol)` | 투자자 (investor) |
| `useKisMember(symbol)` | 투자자 (member) |
| `useKisProgramByStock(symbol)` | 투자자 (program) |
| `useKisDailyCreditBalance(symbol)` | 투자자 (credit) |
| `useKisInterestGroups()` | KIS데이터 |
| `useKisInterestStocks(groupId)` | KIS데이터 |
| `useKisOrderCash()` | mutation: KIS 주문 |
| `useKisOrderCancel()` | mutation: KIS 취소 |

**Mutations**: `usePlaceOrder()`, `useModifyOrder()`, `useCancelOrder()`

**WebSocket**: `useOrderWebSocket()`, `useStockPriceStream(symbol)`, `useStockPriceStream(marketSymbols)`

**Store**: `useTradingStore`, `useRealtimeStore`, `useUIStore`, `useQueryClient`

---

### 5.3 Intelligence

**경로**: `/intelligence` | **구조**: 2-Tier Mega-Tab (3개 그룹)

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 검색바: [종목/뉴스 통합검색]  자동완성 드롭다운                │
├──────────────────────────────────────────────────────────────┤
│ Market Pulse Strip (항상 표시)                                 │
│ [장 상태 배지] KOSPI 2,680 +18.5  KOSDAQ 870 -3.2  감성: 68  │
│ 상승1위: XXX(+8.2%) | 하락1위: YYY(-5.1%)                    │
├──────────────────────────────────────────────────────────────┤
│ ┌────────────────────────────────────────────────────────┐   │
│ │ [시장·뉴스] [AI·분석 🔴3]                              │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │ 서브탭: [브리핑] [뉴스·공시] (시장·뉴스 선택 시)          │   │
│ │ (AI·분석은 서브탭 없이 단일 페이지)                      │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │                                                        │   │
│ │  ← 선택된 서브탭 콘텐츠 →                              │   │
│ │                                                        │   │
│ │  (종목 선택 시 우측에 보조 위젯 패널 표시)               │   │
│ │  SignalRadarChart | ForecastChart | AnomalyAlertPanel   │   │
│ │  CandlestickMiniChart | InstitutionalFlowChart          │   │
│ │  MultiTimeframePanel | VolatilityBand | OrderBookDepth   │   │
│ │  DisclosureTimeline | SentimentTrendChart                │   │
│ │  WatchlistAISummary | StockComparisonView                │   │
│ │                                                        │   │
│ └────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

#### Mega-Tab → 서브탭 매핑 상세

| Mega-Tab | Key | 서브탭 Key | 서브탭 라벨 | 컴포넌트 (Dynamic) | 주요 API |
|----------|-----|-----------|------------|-------------------|---------|
| 시장·뉴스 | `market-news` | `briefing` | 브리핑 | `BriefingTab` + `SentimentTrendChart` | `useAIBriefing(date)` |
| | | `news` | 뉴스·공시 | `NewsTab` + `CalendarTab` + `DisclosureTimeline` | `useESNewsSearch(query)`, `useEconomicCalendar()` |
| AI·분석 | `ai-analysis` | `ai` | AI 분석 | 단일 통합: `AIAnalysisTab` + `ConsensusTab` + `RecommendationsContent` + `PredictionContent` + `OpportunitiesTab` + `ScannerTab` + 14개 위젯 | 모든 AI/예측 API |

**서브탭 표시**: AI·분석 그룹은 서브탭 1개이므로 서브탭 바 미표시 (mega-tab 클릭으로 직접 진입)

**알림 배지**: 시장·뉴스 탭에 `useAILatestNews({limit:5,hours:6})` 결과 수 표시, AI·분석 탭에 관심종목 고신뢰 시그널 수 표시

#### 검색 인터랙션

```
검색 입력 (debounce 300ms)
  ├── activeTab === 'news' → useNewsSuggest(query) → 뉴스 키워드 제안
  └── activeTab !== 'news' → useSearchStocks(query, 8) → 종목 목록

검색 결과 클릭 →
  ├── "AI 분석" 버튼 → setActiveTab('ai') + symbol
  └── "뉴스·공시" 버튼 → setActiveTab('news') + query

Top Gainer/Loser 클릭 → AI 분석 탭으로 이동 + symbol
```

#### 보조 위젯 (Intelligence Widgets)

| 위젯 | 용도 |
|------|------|
| `IntelligenceDashboard` | 종합 대시보드 |
| `SignalRadarChart` | 신호 레이더 차트 |
| `ForecastChart` | 예측 차트 |
| `AnomalyAlertPanel` | 이상치 알림 |
| `CandlestickMiniChart` | 미니 캔들 차트 |
| `InstitutionalFlowChart` | 기관 수급 차트 |
| `MultiTimeframePanel` | 멀티 타임프레임 |
| `OrderBookDepth` | 호가 깊이 |
| `DisclosureTimeline` | 공시 타임라인 |
| `SentimentTrendChart` | 감성 추이 |
| `VolatilityBand` | 변동성 밴드 |
| `WatchlistAISummary` | 관심종목 AI 요약 |
| `StockComparisonView` | 종목 비교 |
| `MarketHeatmapTab` | 시장 히트맵 |

#### API 연동

| Hook | 소스 | 용도 |
|------|------|------|
| `useNewsSuggest(query)` | intelligence-queries | 뉴스 자동완성 |
| `useSearchStocks(query, 8)` | stock-queries | 종목 자동완성 |
| `useMarketStatus()` | market-queries | Market Pulse Strip |
| `useMarketOverview()` | market-queries | Market Pulse Strip |
| `useMarketSentiment()` | market-queries | 감성 배지 |
| `useAILatestNews({limit:5, hours:6})` | intelligence-queries | 이벤트 탭 배지 |
| `useWatchlist()` | social-queries | 관심종목 배치 스코어용 |
| `usePredictionBatchScores(watchlist, 30)` | prediction-queries | 알림 배지 계산 |

---

### 5.4 Market

**경로**: `/market` | **구조**: 2-Tier Mega-Tab (4개 그룹)

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ Market Index Cards (4열 그리드)                                │
│ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐                         │
│ │KOSPI │ │KOSDAQ│ │S&P500│ │감성지수│                        │
│ │2,680 │ │ 870  │ │5,200 │ │ 68/100│                        │
│ │+0.7% │ │-0.4% │ │+0.2% │ │ Greed │                        │
│ └──────┘ └──────┘ └──────┘ └──────┘                         │
├──────────────────────────────────────────────────────────────┤
│ ┌────────────────────────────────────────────────────────┐   │
│ │ [시장·업종] [순위·랭킹] [수급·동향] [검색·특화]         │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │ 서브탭: [상승|하락|거래량|히트맵|업종|매크로|캘린더]     │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │ PeriodSelector: [1일|1주|1달]  검색: [종목 필터]        │   │
│ │                                                        │   │
│ │ StockTable (50개 행)                                    │   │
│ │ 모바일: 수평 스크롤 카드 / 데스크톱: 컬럼 테이블         │   │
│ │ 실시간 시세 오버레이 (WS, 상위 20개)                     │   │
│ └────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

#### Mega-Tab → 서브탭 매핑 상세

| Mega-Tab | Key | 서브탭 Key | 라벨 | 컴포넌트 | Lazy |
|----------|-----|-----------|------|---------|------|
| 시장·업종 | `market-index` | `gainers` | 상승 | `StockTable` (상승 50) | No |
| | | `losers` | 하락 | `StockTable` (하락 50) | No |
| | | `active` | 거래량 | `StockTable` (거래활발 50) | No |
| | | `heatmap` | 히트맵 | `MarketHeatmapTab` | **Yes** |
| | | `sectors` | 업종 | 업종성과 + 순환분석 차트 | No |
| | | `macro` | 매크로 | 수익률 곡선 + 역사적 스프레드 | No |
| | | `calendar` | 캘린더 | 경제 이벤트 캘린더 (7/30/90일) | No |
| 순위·랭킹 | `ranking` | `kis-ranking` | KIS순위 | **10 서브탭** (아래 상세) | No |
| | | `short-credit` | 공매도/신용 | `ShortSellCreditPanel` | **Yes** |
| 수급·동향 | `flow-trend` | `flow` | 수급 | 기관수급 흐름 (기간 선택) | No |
| | | `ws-types` | WS유형 | `WsTypesPanel` | **Yes** |
| 검색·특화 | `screener-special` | `condition-search` | 조건검색 | `LsConditionSearchPanel` | **Yes** |
| | | `etf-elw` | ETF/ELW | `EtfElwPanel` | **Yes** |

#### KIS 순위 상세 탭 (kis-ranking 서브탭 내부, Mega-Tab > Sub-Tab > Detail-Tab)

| 서브탭 ID | 라벨 | Hook | 설명 |
|-----------|------|------|------|
| `fluctuation` | 등락 | `useKisFluctuationDetail()` | 등락률 상세 |
| `volume` | 거래량 | `useKisVolumeSurge()` | 거래량 급증 |
| `highlow` | 신고저 | `useKisNewHighlow()` | 신고가/신저가 |
| `interest` | 관심 | `useKisTopInterest()` | 관심종목 순위 |
| `investor` | 투자자 | `useKisInvestorDailyMarket()` | 투자자별 매매 |
| `program` | 프로그램 | `useKisProgramToday()` | 프로그램 매매 |
| `bulk` | 대량 | `useKisBulkTrans()` | 대량 거래 |
| `capture` | 상하한 | `useKisCaptureUplow()` | 상하한 포착 |
| `overtime-fluct` | 시간외등락 | `useKisOvertimeFluctuation()` | 시간외 등락 |
| `overtime-vol` | 시간외거래량 | `useKisOvertimeVolume()` | 시간외 거래량 |

> **v3.16 삭제**: `quick`(급변), `growth`(성장), `updown`(상하비) — KIS API 미지원 스텁 제거

> 각 서브탭은 `enabled: activeTab === 'kis-ranking' && kisRankSub === '...'` 조건으로 lazy fetch

#### 인터랙션

```
종목 행 클릭 → setSelectedSymbol(symbol) → navigate('/terminal')
Period 토글 (1d/1w/1m) → 상승/하락/거래량 테이블 refetch
캘린더 기간 (7/30/90) → economicCalendar refetch
수급 기간 → institutionalFlow refetch
```

#### 기타 API 연동

| Hook | 서브탭 |
|------|--------|
| `useMarketOverview()` | StatCards (상단) |
| `useMarketGainers(50, period)` | gainers |
| `useMarketLosers(50, period)` | losers |
| `useMarketActive(50, period)` | active |
| `useMarketHeatmap()` | heatmap |
| `useMarketSectors()` | sectors |
| `useSectorRotation()` | sectors |
| `useYieldCurve()` | macro |
| `useHistoricalSpread(30)` | macro |
| `useInstitutionalFlow(_, days)` | flow |
| `useEconomicCalendar(start, end)` | calendar |
| `useStockPriceStream(symbols)` | 실시간 시세 |

**Store**: `useTradingStore`, `useServiceStatus('websocket')`, `useServiceStatus('kisApi')`

---

### 5.5 Portfolio

**경로**: `/portfolio` | **구조**: 2-Tier Mega-Tab (3개 그룹)

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ Portfolio Summary Cards (3열)                                  │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐                      │
│ │ 총 평가액  │ │ 총 손익   │ │ 오늘 손익 │                     │
│ │ ₩XXX,XXX │ │₩+XX,XXX │ │₩+X,XXX  │                      │
│ └──────────┘ └──────────┘ └──────────┘                      │
├──────────────────────────────────────────────────────────────┤
│ ┌────────────────────────────────────────────────────────┐   │
│ │ [종합잔고] [손익·성과] [권리·배당]                       │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │ 서브탭: [보유|계좌|KIS잔고]                              │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │ 자산추이: [PnL|잔고] 기간: [90일]   새로고침 🔄         │   │
│ │ EquityCurve Chart (AreaChart)                           │   │
│ │                                                        │   │
│ │ 보유종목 테이블 (정렬: 종목/비중/수량/평균/현재가/손익)   │   │
│ │ │ 종목명     │ 비중  │ 수량 │ 평균가 │ 현재가 │ P&L     │ │
│ │ │ 삼성전자   │ 35.2% │ 100 │ 67,000│ 68,500│ +₩150K │ │
│ │ │ ...       │       │      │       │       │        │ │
│ │                                                        │   │
│ │ 섹터 파이차트 (Recharts PieChart)                        │   │
│ └────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

#### Mega-Tab → 서브탭 매핑 상세

| Mega-Tab | Key | 서브탭 Key | 라벨 | 컴포넌트 | Lazy |
|----------|-----|-----------|------|---------|------|
| 종합잔고 | `total-holdings` | `holdings` | 보유 | `PortfolioHoldingsContent` | No |
| | | `account` | 계좌 | `AccountPage` | **Yes** |
| | | `kis-balance` | KIS잔고 | `KisBalanceTab` (내부: balance/ccnl/ccld) | No |
| 손익·성과 | `pnl-performance` | `reports` | 리포트 | `ReportsPage` | **Yes** |
| | | `risk` | 리스크 | `RiskDashboard` | **Yes** |
| | | `enhanced-risk` | 심화분석 | `PortfolioRiskEnhanced` | **Yes** |
| | | `correlation` | 상관 | `LazyCorrelationMatrixPanel` | **Yes** |
| 권리·배당 | `rights-dividend` | `dividend` | 배당 | `DividendTab` | **Yes** |
| | | `rebalance` | 리밸런싱 | `RebalancePage` | **Yes** |

#### KIS잔고 상세 탭 (kis-balance 서브탭 내부, Mega-Tab > Sub-Tab > Detail-Tab)

| 탭 | Hook | 표시 |
|-----|------|------|
| balance | `useKisBalance()` | KIS 잔고 스냅샷 테이블 |
| ccnl | `useKisCcnl()` | 체결/취소 내역 |
| ccld | `useKisDailyCcld()` | 일별 결제 데이터 |

#### WebSocket 연동

| Hook | 이벤트 | 동작 |
|------|--------|------|
| `usePositionWebSocket()` | position update/close | invalidate portfolio, positions, balance |
| `useAccountWebSocket()` | balance change | invalidate balance queries |
| `useSocket().subscribe` | `quote:{symbol}` for each position | 실시간 시세 업데이트 |

> ⚠ KIS API 미연결 시 배너: "KIS API 연결이 끊어져 있습니다" (`!useServiceStatus('kisApi')`)

#### API 연동

| Hook | 서브탭 | 데이터 |
|------|--------|--------|
| `useUnifiedPositions()` | holdings | KIS 우선 통합 포지션 |
| `usePnLReport({start, end})` | reports | 일별 P&L 시리즈 |
| `useEquityCurve(period)` | reports | 자산 추이 |
| `useKisBalance()` | kis-balance | KIS 잔고 스냅샷 |
| `useKisCcnl()` | kis-balance (ccnl) | 체결/취소 내역 |
| `useKisDailyCcld()` | kis-balance (ccld) | 일별 결제 데이터 |

**WebSocket**: `usePositionWebSocket()`, `useAccountWebSocket()`, `useSocket()`
- 포지션/계좌 이벤트 → portfolio/positions/balance 쿼리 자동 무효화

**분석 지표**: Sharpe ratio, Sortino ratio, Max drawdown, 승률, 월별 P&L 분해

---

### 5.6 Strategy

**경로**: `/strategy` | **구조**: 2-Tier Mega-Tab (2개 그룹)
**Auth**: `<RequireScope scope="trade">` 필수

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 검색/필터바: [키워드검색] [상태: 전체|활성|중지|대기] [+ 새전략]│
│ BotStatusMonitor (항상 표시)                                   │
├──────────────────────────────────────────────────────────────┤
│ ┌────────────────────────────────────────────────────────┐   │
│ │ [전략연구소] [트레이딩봇]                                │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │ 서브탭: [전략목록|분석|도구]                              │   │
│ ├────────────────────────────────────────────────────────┤   │
│ │                                                        │   │
│ │ 전략 카드 그리드 (3열)                                   │   │
│ │ ┌──────────┐ ┌──────────┐ ┌──────────┐                │   │
│ │ │ Mean Rev  │ │ Momentum │ │ ML Pred  │                │   │
│ │ │ ● 활성    │ │ ○ 중지   │ │ ◐ 대기   │                │   │
│ │ │ P&L +5.2% │ │ P&L -1.3%│ │ P&L +2.1%│                │   │
│ │ │ 승률 62%  │ │ 승률 45% │ │ 승률 58% │                │   │
│ │ │ [시작/중지] [설정⚙] [삭제🗑]                          │   │
│ │ └──────────┘ └──────────┘ └──────────┘                │   │
│ │                                                        │   │
│ │ (전략 선택 시 하부에 상세 패널 확장)                      │   │
│ │ StrategyTradeDetail + AIStrategyInsights                │   │
│ └────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

#### Mega-Tab → 서브탭 매핑 상세

| Mega-Tab | Key | 서브탭 Key | 라벨 | 컴포넌트 | Lazy |
|----------|-----|-----------|------|---------|------|
| 전략연구소 | `lab` | `strategies` | 전략목록 | `StrategyCard` × N (그리드) | No |
| | | `analysis` → | `performance` | 성과비교 | `StrategyComparison` | No |
| | | | `backtest` | 백테스트 | `BacktestDashboard` + `BacktestReport` | No |
| | | | `bt-history` | BT히스토리 | 히스토리 테이블 | No |
| | | `tools` → | `journal` | 매매일지 | `JournalPage` | **Yes** |
| | | | `position-sizing` | 포지션사이징 | `PositionSizingPanel` | **Yes** |
| | | | `algo-execution` | 알고실행 | `AlgoExecutionPanel` | **Yes** |
| 트레이딩봇 | `bot` | `execution` → | `bot` | 봇제어 | `BotPage` | **Yes** |
| | | | `paper` | 모의투자 | `PaperTradingPage` | **Yes** |
| | | | `logs` | 실시간로그 | `LiveLogs` | No |

#### 전략 유형 (8종)

| 유형 | 설명 |
|------|------|
| `mean_reversion` | 평균회귀 전략 |
| `momentum` | 모멘텀 전략 |
| `ml_prediction` | ML 예측 기반 |
| `pair_trading` | 페어트레이딩 |
| `breakout` | 돌파 전략 |
| `grid` | 그리드 전략 |
| `dca` | 적립식(Dollar Cost Averaging) |
| `custom` | 사용자 정의 |

#### `/strategy/new` — 전략 생성 위저드

```
Step 1: 전략 유형 선택 (8종 카드)
  → Step 2: 파라미터 설정 (종목, 기간, 진입/청산 조건, 리스크 설정)
    → useKisPsearchTitle() — KIS 조건검색 제목 조회
    → useKisPsearchResult(seqNo) — 검색 결과 종목 리스트
    → useKisQuote(symbol) — 선택 종목 시세 확인
    → useKisFinanceRatio(symbol) — 재무비율 참조
  → Step 3: 리뷰 & 배포
    → useCreateStrategy.mutate()
```

#### 인터랙션 플로우

```
전략 시작 → useStartStrategy.mutate(id) → invalidate strategy(id), strategies()
전략 중지 → useStopStrategy.mutate(id) → invalidate + toast
전략 삭제 → 확인 다이얼로그 → useDeleteStrategy.mutate(id)
백테스트 → useRunBacktest.mutate({id, start, end, capital}) → BacktestReport
최적화 → useOptimizeStrategy.mutate({id, params, ranges}) → OptimizationHeatmap
봇 시작 → useStartBot.mutate() → invalidate botStatus()
```

#### API 연동

| Hook | 서브탭 | 설명 |
|------|--------|------|
| `useStrategies()` | strategies | 전략 목록 |
| `useStrategiesPerformance(ids)` | strategies | 배치 성과 |
| `useRecentLogs({limit, search})` | logs | 폴링 로그 |
| `useBacktestHistory()` | bt-history | 히스토리 |
| `useJournalEntries()` | tools | 매매일지 |
| `useAIOpportunities()` | strategies | AI 기회 |
| `useBotSentiment()` | bot | 봇 센티먼트 |
| `useStockNames(symbols)` | - | 종목명 |
| `useKisQuote(symbol)` | analysis | 시세 |
| `useKisVolumeSurge()` | bot | 거래량 급등 |
| `useKisProgramToday()` | bot | 프로그램 매매 |
| `useLsStockChart()` | analysis | LS 차트 |
| `useLsTradeStrength()` | analysis | 체결 강도 |

**Mutations**: `useStartStrategy()`, `useStopStrategy()`, `usePauseStrategy()`, `useUpdateStrategy()`, `useDeleteStrategy()`, `useRunBacktest()`, `useOptimizeStrategy()`

---

### 5.7 Recommendations

**경로**: `/recommendations` | **구조**: 단순 레이아웃 (mega-tab 아님)

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 정렬: [종합|DART|LLM|거래량|촉매] 필터: [키워드 검색]         │
├──────────────────────────────────────────────────────────────┤
│ 추천 카드 그리드 (종합 점수 순)                                │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐          │
│ │ #1 삼성전자    │ │ #2 SK하이닉스  │ │ #3 NAVER     │          │
│ │ Score: 85     │ │ Score: 78     │ │ Score: 72     │          │
│ │ DART: 92     │ │ LLM:  85     │ │ Volume: 88   │          │
│ │ Sentiment: 78│ │ Catalyst: 72 │ │ FinBERT: 68  │          │
│ │ keywords: [] │ │ keywords: [] │ │ keywords: [] │          │
│ │ [매수] [AI분석]│ │ [매수] [AI분석]│ │ [매수] [AI분석]│          │
│ └──────────────┘ └──────────────┘ └──────────────┘          │
├──────────────────────────────────────────────────────────────┤
│ 선택 종목 상세분석 패널                                        │
│ ┌──────────┬──────────┬──────────┬──────────┐               │
│ │ 가격차트  │ DART공시  │ 관련뉴스  │ 수급요약  │              │
│ │ Area(90일)│ 90일 내   │ 감성 15건 │ 기관30일  │              │
│ │ 현재가 +% │ 주요공시  │ 긍정/부정 │ 순매수그래│              │
│ └──────────┴──────────┴──────────┴──────────┘               │
│ ┌──────────────────────────────────────────────┐             │
│ │ 보조: KIS재무비율, 배당률, 예상체결가, KSD배당 │             │
│ │ RecommendationsSupplementary (lazy)           │             │
│ └──────────────────────────────────────────────┘             │
└──────────────────────────────────────────────────────────────┘
```

#### 카드 데이터 구조

| 필드 | 타입 | 설명 |
|------|------|------|
| `rank` | number | 종합 순위 |
| `symbol` | string | 종목코드 |
| `total_score` | number (0-100) | 종합 점수 |
| `dart_score` | number | DART 공시 점수 |
| `llm_score` | number | LLM 분석 점수 |
| `volume_ratio` | number | 거래량 비율 |
| `catalyst_strength` | number | 촉매 강도 |
| `positive_prob` | number (0-1) | FinBERT 긍정 확률 |
| `keywords` | string[] | 핵심 키워드 |

#### 인터랙션

```
카드 클릭 → 상세분석 패널 확장 (DART, 뉴스, 감성, 수급 데이터 로드)
"매수" 버튼 → QuickBuyDialog (수량, 유형 선택) → usePlaceOrder.mutate()
"AI 분석" 버튼 → useAnalyzeStock.mutate(symbol) → 로딩 → 분석 결과 표시
보유 종목 배지 → useUnifiedPositions() 결과에서 symbol 매칭 시 표시
```

#### API 연동

| Hook | 용도 |
|------|------|
| `useCrawlerRecommendations()` | 추천 카드 그리드 |
| `useSentimentRecent(symbol, 15)` | 관련 뉴스 |
| `useDisclosures(symbol, 90)` | DART 공시 |
| `useStockHistory(symbol, period)` | 가격 차트 |
| `useSentimentSummary(symbol, 7)` | 7일 감성 통계 |
| `useInstitutionalFlow(symbol, 30)` | 수급 요약 |
| `useAnalyzeStock(symbol)` | AI 심층 분석 |
| `useUnifiedPositions()` | 보유 여부 배지 |
| `usePlaceOrder()` | 빠른 주문 |
| `useKisQuote(symbol)` | 현재가 |
| `useKisFinanceRatio(symbol)` | 재무비율 |
| `useKisDividendRate(symbol)` | 배당률 |
| `useKisExpClosing(symbol)` | 만기/결산 |
| `useKisKsdDividend(symbol)` | KSD 배당 내역 |

---

### 5.8 Prediction

**경로**: `/prediction` | **구조**: 검색 기반 단일 페이지 (탭 없음, 종목 선택 시 패널 확장)

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ [🔍 종목 검색]  최근 조회: [삼성전자] [SK하이닉스] [NAVER]     │
│  CommandPalette + StockSearch (debounce 300ms)                │
├──────────────────────────────────────────────────────────────┤
│ ┌─ 종합 AI 스코어 ───────┬─ 시그널 분해 ──────────────────┐  │
│ │                        │                                │  │
│ │   ScoreGauge (원형)    │  SignalBreakdown (6개 막대)     │  │
│ │   ┌───────┐           │  ┌──┐                          │  │
│ │   │  78   │           │  │██│ ML         : 82          │  │
│ │   │ /100  │           │  │██│ Technical  : 75          │  │
│ │   │ 매수  │           │  │██│ SupplyDemand: 71         │  │
│ │   └───────┘           │  │██│ Timeseries : 80          │  │
│ │   action: BUY         │  │██│ Event      : 68          │  │
│ │   confidence: 0.78    │  │██│ Sentiment  : 76          │  │
│ │                        │  └──┘                          │  │
│ │  컬러: score≥70 green  │  각 막대: (score/100)*width    │  │
│ │        score≥40 yellow │  클릭 → 해당 시그널 상세 tooltip│  │
│ │        score<40 red    │                                │  │
│ └────────────────────────┴────────────────────────────────┘  │
├──────────────────────────────────────────────────────────────┤
│ 5일 예측 차트 (ForecastChart)                                 │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ Area Chart (Recharts)                                    │ │
│ │  ──── actual (과거 30일)                                 │ │
│ │  ---- predicted (5일)                                    │ │
│ │  ░░░░ confidence interval (upper/lower bound)            │ │
│ │  X축: 날짜 | Y축: 가격 (toLocaleString('ko-KR'))         │ │
│ └──────────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────────┤
│ ⚠ 이상 탐지 알림 카드 (AnomalyAlertCards)                     │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐          │
│ │ 🔴 급등 감지  │ │ 🟡 거래량 이상 │ │ 🔵 패턴 탐지  │          │
│ │ +8.5% (1h)   │ │ 3.2x 평균대비 │ │ 헤드앤숄더    │          │
│ │ severity: high│ │ severity: med │ │ severity: low │          │
│ │ detected_at  │ │ detected_at  │ │ detected_at  │          │
│ └──────────────┘ └──────────────┘ └──────────────┘          │
├──────────────────────────────────────────────────────────────┤
│ 배치 스캔 결과 테이블 (BatchScanTable)                         │
│ [전체 스캔 실행] (usePredictionBatchScoresMutation)            │
│ ┌──────┬──────┬────┬──────┬────┬────┬─────┬────┬────┬────┐  │
│ │ 순위 │ 종목명│점수│ 행동 │신뢰│ ML │ Tech│ Sup│ TS │ Evt│  │
│ ├──────┼──────┼────┼──────┼────┼────┼─────┼────┼────┼────┤  │
│ │  1   │삼성전│ 85 │ BUY  │0.85│ 88 │  82 │ 79 │ 86 │ 80 │  │
│ │  2   │SK하이│ 78 │ BUY  │0.78│ 82 │  75 │ 71 │ 80 │ 68 │  │
│ │ ...  │ ...  │... │ ...  │... │... │ ... │... │... │... │  │
│ └──────┴──────┴────┴──────┴────┴────┴─────┴────┴────┴────┘  │
│ 정렬: 점수↓ | 필터: action=[BUY|SELL|HOLD] | 페이징: 20/page │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동 상세

| Hook | 엔드포인트 | staleTime | 파라미터 | 용도 |
|------|-----------|-----------|---------|------|
| `usePredictionScore(symbol)` | `GET /prediction/score/{symbol}` | 5m | symbol (enabled: !!symbol) | 종합 AI 스코어 + 6개 컴포넌트 점수 |
| `usePredictionForecast(symbol, 5)` | `GET /prediction/forecast/{symbol}` | 5m | symbol, days=5 | 5일 예측값 + upper/lower 신뢰구간 |
| `usePredictionAnomalies(symbol)` | `GET /prediction/anomalies/{symbol}` | 2m | symbol | 이상 탐지 알림 리스트 (severity별 정렬) |
| `usePredictionBatchScoresMutation()` | `POST /prediction/batch-scores` | - | symbols[] (mutation) | 전체 종목 배치 스캔, 결과 테이블 표시 |
| `useStockNames(symbols)` | `GET /stocks/names` | ∞ | symbols[] | 종목명 resolve (코드→이름 매핑) |

#### 인터랙션

```
1. 종목 검색 입력 (debounce 300ms)
   → StockSearch suggest 드롭다운 표시
   → 종목 선택 시 URL 파라미터 갱신 (?symbol=005930)
   → usePredictionScore + usePredictionForecast + usePredictionAnomalies 동시 fetch

2. ScoreGauge 클릭
   → 종합 점수 상세 모달 (컴포넌트별 가중치, 변동 추이)

3. SignalBreakdown 각 막대 hover
   → Tooltip: 시그널명, 점수, 전일 대비 변동, 최근 7일 추세 sparkline

4. ForecastChart 영역
   → 마우스 hover: crosshair + 예측가/신뢰구간 상하한 표시
   → 클릭: 해당 날짜의 상세 예측 데이터 팝오버

5. "전체 스캔 실행" 버튼
   → usePredictionBatchScoresMutation.mutate()
   → 로딩 프로그레스 바 표시
   → 완료 시 BatchScanTable 갱신, toast("스캔 완료: N종목 분석")

6. 최근 조회 종목 칩
   → localStorage 기반 최근 5종목 기록
   → 칩 클릭 → 해당 종목 즉시 로드
```

#### 보호 로직

- symbol이 없으면 ScoreGauge/ForecastChart/AnomalyAlertCards 숨기고 검색 안내 메시지 표시
- BatchScanTable은 symbol 없이도 독립적으로 실행 가능
- 이상 탐지 데이터가 빈 배열이면 "이상 탐지 없음" 카드 표시

---

### 5.9 Settings

**경로**: `/settings` | **구조**: 2-Tier 그룹 탭 (5개 그룹)

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ Quick Summary Bar                                             │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐        │
│ │ 👤 admin  │ │ ⚡ 원클릭  │ │ 🔔 알림   │ │ 🎨 다크   │        │
│ │ (관리자)  │ │ 활성 🟢   │ │ 활성 🟢   │ │ 현재 테마 │        │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘        │
├──────────────────────────────────────────────────────────────┤
│ [계정] [알림] [외관] [연동] [관리자*]                          │
│  ↑ Mega-Tab 그룹 (* admin만 표시)                             │
├──────────────────────────────────────────────────────────────┤
│ (서브탭 영역 — 선택된 Mega-Tab에 따라 변경)                     │
│                                                              │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ 계정 선택 시:                                             │ │
│ │ [프로필] [보안] [거래설정]                                  │ │
│ │  - 프로필: 아바타, 이름, 이메일, 역할 표시                    │ │
│ │  - 보안: 비밀번호 변경, 세션 관리, 로그아웃/전체 로그아웃      │ │
│ │  - 거래설정: 기본 주문수량, 원클릭 활성화, 슬리피지 허용치     │ │
│ │                                                           │ │
│ │ 알림 선택 시:                                              │ │
│ │ [알림설정] [가격알림] [알림센터]                               │ │
│ │  - 알림설정: 텔레그램 연동, 이메일 알림, 알림 종류별 토글      │ │
│ │  - 가격알림: CRUD 테이블 (종목, 조건, 가격, 상태)            │ │
│ │  - 알림센터: 미읽음/전체 필터, 알림 리스트 + 일괄 읽음 처리    │ │
│ │                                                           │ │
│ │ 외관 선택 시:                                              │ │
│ │ (서브탭 없음 — 단일 패널)                                    │ │
│ │  ThemeSettingsPanel: 라이트/다크/시스템 선택, 미리보기         │ │
│ │                                                           │ │
│ │ 연동 선택 시:                                              │ │
│ │ [KIS 연동] [시스템상태] [AI 모델]                              │ │
│ │  - KIS: API Key/Secret 입력, 계좌번호, 연결 테스트 버튼      │ │
│ │  - 시스템상태: Backend/Crawler/Redis/ES/WS 서비스 상태 표시  │ │
│ │  - AI 모델: 모델 선택, 파라미터 설정                          │ │
│ │                                                           │ │
│ │ 관리자 선택 시: (admin scope 필요)                           │ │
│ │  사용자 관리, 시스템 설정, 로그 뷰어                          │ │
│ └──────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
```

#### Mega-Tab → 서브탭 상세 매핑

| Mega-Tab | 서브탭 | 컴포넌트 | Lazy | API 훅 |
|----------|--------|----------|------|--------|
| 계정 (`account`) | profile | `ProfileForm` | ✗ | `useUserProfile()`, `useUpdateProfile()` |
| | security | `SecurityTab` | ✓ | `authApi.logout()`, `authApi.logoutAll()` |
| | trading | `TradingSettingsForm` | ✓ | `useUserPreferences()`, `useUpdatePreferences()` |
| 알림 (`notifications`) | settings | `NotificationSettingsForm` | ✗ | `useNotificationSettings()`, `useUpdatePreferences()` |
| | price-alerts | `PriceAlertsCRUD` | ✓ | `usePriceAlerts()`, `useCreatePriceAlert()`, `useDeletePriceAlert()` |
| | notification-center | `NotificationCenter` | ✓ | `useNotifications(filter)`, `useMarkAllRead()` |
| 외관 (`appearance`) | *(없음)* | `ThemeSettingsPanel` | ✗ | - (useThemeStore만 사용) |
| 연동 (`integration`) | kis | `KISIntegrationTab` | ✗ | `useKISConnectionTest()`, `useUpdateKISCredentials()` |
| | system-status | `SystemStatusPanel` | ✓ | `useServiceStatus()`, `useHealthCheck()` |
| | ai-model | `AIModelTab` | ✓ | AI 모델 선택/설정 |
| 관리자 (`admin`) | *(단일)* | `AdminPanel` | ✓ | `useAdminUsers()`, `useAdminSettings()` |

#### Quick Summary 데이터 소스

| 항목 | 데이터 소스 | 표시 형식 |
|------|-----------|----------|
| 계정 | `useUserProfile().data` | `{username}` + 역할 배지 (admin/trader/viewer) |
| 원클릭 | `useUserPreferences().data.one_click_enabled` | 활성 🟢 / 비활성 🔴 |
| 알림 | `useNotificationSettings().data.enabled` | 활성 🟢 / 비활성 🔴 |
| 테마 | `useThemeStore().theme` | "라이트" / "다크" / "시스템" |

#### API 연동 상세

| Hook | 엔드포인트 | staleTime | Mutation 후 invalidation |
|------|-----------|-----------|------------------------|
| `useUserProfile()` | `GET /users/me` | 10m | - |
| `useUpdateProfile()` | `PATCH /users/me` | - | `['user', 'profile']` |
| `useUserPreferences()` | `GET /users/me/preferences` | 10m | - |
| `useUpdatePreferences()` | `PATCH /users/me/preferences` | - | `['user', 'preferences']` |
| `useNotificationSettings()` | `GET /notifications/settings` | 5m | - |
| `useSendTelegramTest()` | `POST /notifications/telegram/test` | - | toast 결과만 |
| `usePriceAlerts()` | `GET /notifications/price-alerts` | 2m | - |
| `useCreatePriceAlert()` | `POST /notifications/price-alerts` | - | `['notifications', 'price-alerts']` |
| `useDeletePriceAlert()` | `DELETE /notifications/price-alerts/{id}` | - | `['notifications', 'price-alerts']` |
| `useNotifications(filter)` | `GET /notifications` | 1m | - |
| `useMarkAllRead()` | `POST /notifications/mark-all-read` | - | `['notifications']` |
| `useKISConnectionTest()` | `POST /kis/connection-test` | - | toast 결과만 |
| `useHealthCheck()` | `GET /health` | 30s | - |
| `authApi.logout()` | `POST /auth/logout` | - | 전체 쿼리 캐시 clear + redirect `/login` |
| `authApi.logoutAll()` | `POST /auth/logout-all` | - | 전체 쿼리 캐시 clear + redirect `/login` |

**Store**: `useUserSettingsStore` (로컬 UI 상태), `useThemeStore` (테마 상태, localStorage persist)

#### 인터랙션

```
1. Mega-Tab 전환
   → URL 파라미터 갱신 (?tab=notifications&sub=price-alerts)
   → Lazy 컴포넌트 동적 로드

2. 프로필 저장
   → useUpdateProfile.mutate(formData)
   → 성공: toast("프로필 업데이트 완료") + Quick Summary 아바타 갱신

3. 텔레그램 테스트
   → useSendTelegramTest.mutate()
   → 성공: toast("텔레그램 메시지 전송 완료") / 실패: toast("텔레그램 연동 실패")

4. KIS 연결 테스트
   → useKISConnectionTest.mutate({appkey, appsecret, account})
   → 성공: 연결 상태 🟢 표시 + toast / 실패: 오류 메시지 + 가이드 링크

5. 로그아웃
   → authApi.logout() → queryClient.clear() → router.push('/login')
   → 전체 로그아웃: authApi.logoutAll() → 모든 세션 무효화

6. 가격 알림 CRUD
   → 추가: 종목 검색 → 조건 설정 (이상/이하/변동률) → 가격 입력 → 저장
   → 삭제: 확인 다이얼로그 → useDeletePriceAlert.mutate(id)
   → 알림 발동 시 WebSocket 이벤트 + 토스트 표시
```

#### 권한별 표시

| 역할 | 표시되는 Mega-Tab |
|------|-----------------|
| admin | 계정, 알림, 외관, 연동, 관리자 (전체) |
| trader | 계정, 알림, 외관, 연동 |
| viewer | 계정, 알림, 외관 |

---

### 5.10 인증 페이지

모든 인증 페이지는 풀스크린 그래디언트 배경 (`from-background via-background to-primary/5`)

#### 레이아웃

```
┌────────────────────────────────────────────────────────┐
│ 전체 화면 그래디언트 배경                                │
│                                                        │
│        ┌────────────────────────────┐                  │
│        │      KIS Trading Logo      │                  │
│        │                            │                  │
│        │   ┌──────────────────┐     │                  │
│        │   │ 이메일/사용자명    │     │                  │
│        │   └──────────────────┘     │                  │
│        │   ┌──────────────────┐     │                  │
│        │   │ 비밀번호 (눈 토글) │     │                  │
│        │   └──────────────────┘     │                  │
│        │                            │                  │
│        │   [      로그인      ]     │                  │
│        │                            │                  │
│        │   비밀번호 찾기 | 회원가입   │                  │
│        │                            │                  │
│        │   ─── Dev Quicklinks ───   │                  │
│        │   [admin] [trader] [viewer]│                  │
│        │   (NODE_ENV=dev 일 때만)    │                  │
│        └────────────────────────────┘                  │
│                                                        │
└────────────────────────────────────────────────────────┘
```

#### 페이지별 상세

| 경로 | 설명 | 컴포넌트 | API 훅 | 특이사항 |
|------|------|----------|--------|---------|
| `/login` | 로그인 폼 | `LoginForm` | `useLogin()` | Dev quicklinks (admin/trader/viewer), 로그인 성공 시 `returnUrl` 또는 `/dashboard`로 리다이렉트 |
| `/register` | 회원가입 | `RegisterForm` | `useRegister()` | 비밀번호 강도 표시기 (zxcvbn), 이메일 중복 검사 (debounce), 약관 동의 체크 |
| `/forgot-password` | 비밀번호 재설정 요청 | `ForgotPasswordForm` | `useForgotPassword()` | 2단계 UI: ① 이메일 입력 → ② "이메일 전송 완료" 확인 메시지 |
| `/reset-password` | 비밀번호 재설정 | `ResetPasswordForm` | `useResetPassword()` | URL 토큰 기반 (`?token=xxx`), 토큰 만료 시 오류 메시지 + 재요청 링크 |
| `/verify-email` | 이메일 인증 | `VerifyEmailPage` | `useVerifyEmail()` | 자동 검증 (마운트 시 API 호출) → 성공/오류/재전송 3가지 상태, 5초 후 자동 리다이렉트 |

#### 보호 로직

```
- 인증된 사용자가 /login, /register 접근 → 즉시 /dashboard 리다이렉트
- /reset-password에 token 파라미터 없으면 → /forgot-password 리다이렉트
- /verify-email에 token 파라미터 없으면 → /login 리다이렉트
- Dev quicklinks: process.env.NODE_ENV !== 'production' 일 때만 렌더링
- 로그인 실패 시: 429 (rate limit) → "잠시 후 다시 시도해주세요" + 남은 대기 시간 표시
```

---

### 5.11 Admin

**경로**: `/admin` | **구조**: 2-Tier 그룹 탭 (4개 그룹) | **권한**: `admin` scope 필수

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 🛡️ 관리자 대시보드                    [Auto-refresh: ON/OFF] │
├──────────────────────────────────────────────────────────────┤
│ [시스템 헬스] [사용자 관리] [DLQ 관리] [유지보수]               │
│  ↑ Mega-Tab 그룹                                             │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│ === 시스템 헬스 선택 시 ===                                    │
│ ┌─ SystemHealthDashboard ────────────────────────────────┐   │
│ │ Metrics Cards (4col)                                    │   │
│ │ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────────┐               │   │
│ │ │ CPU  │ │Memory│ │ Disk │ │  Uptime   │               │   │
│ │ │ 23%  │ │ 67%  │ │ 45%  │ │ 3d 12h 5m│               │   │
│ │ │ ████ │ │█████ │ │████  │ │ 128 conns │               │   │
│ │ └──────┘ └──────┘ └──────┘ └──────────┘               │   │
│ │ Colors: <50% green | <80% yellow | ≥80% red            │   │
│ ├─────────────────────────────────────────────────────────┤   │
│ │ Service Connections Grid (5col)                         │   │
│ │ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────────┐     │   │
│ │ │  DB  │ │Redis │ │  WS  │ │ TCP  │ │TradingBot│     │   │
│ │ │pool  │ │client│ │status│ │estab │ │mode:paper│     │   │
│ │ │5/20  │ │  12  │ │  🟢  │ │  45  │ │strat: 3  │     │   │
│ │ └──────┘ └──────┘ └──────┘ └──────┘ └──────────┘     │   │
│ ├─────────────────────────────────────────────────────────┤   │
│ │ ┌─ CircuitBreakerPanel ──────────────────────────────┐  │   │
│ │ │ [Polling: ON/OFF] [Reset All] OPEN: 2 🔴           │  │   │
│ │ │ ┌─ Trading Lock ────────────┐                      │  │   │
│ │ │ │ Status: 🔴 LOCKED         │                      │  │   │
│ │ │ │ Reason: Max drawdown hit  │                      │  │   │
│ │ │ │ [Unlock Trading]          │                      │  │   │
│ │ │ └──────────────────────────┘                      │  │   │
│ │ │ Service Cards Grid:                                │  │   │
│ │ │ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐      │  │   │
│ │ │ │KIS_API │ │DATABASE│ │ REDIS  │ │  ES    │      │  │   │
│ │ │ │🟢CLOSED│ │🟢CLOSED│ │🔴 OPEN │ │🟡HALF_ │      │  │   │
│ │ │ │req: 142│ │req: 89 │ │req: 56 │ │req: 34 │      │  │   │
│ │ │ │fail: 0 │ │fail: 1 │ │fail: 12│ │fail: 5 │      │  │   │
│ │ │ │rate:100│ │rate: 99│ │rate: 79│ │rate: 85│      │  │   │
│ │ │ │avg:23ms│ │avg:5ms │ │avg:120m│ │avg:45ms│      │  │   │
│ │ │ │[Reset] │ │[Reset] │ │[Reset] │ │[Reset] │      │  │   │
│ │ │ └────────┘ └────────┘ └────────┘ └────────┘      │  │   │
│ │ └────────────────────────────────────────────────────┘  │   │
│ ├─────────────────────────────────────────────────────────┤   │
│ │ Recent Alerts (max-height scroll)                       │   │
│ │ 🔴 [DB] Connection pool exhausted    2min ago           │   │
│ │ 🟡 [KIS] Rate limit warning          5min ago           │   │
│ │ 🔵 [BOT] Strategy rebalance started  12min ago          │   │
│ └─────────────────────────────────────────────────────────┘   │
│                                                              │
│ === 사용자 관리 선택 시 ===                                    │
│ ┌─ AdminUsersTab ─────────────────────────────────────────┐  │
│ │ [🔍 검색: 사용자명/이메일] (debounce)     X of Y users  │  │
│ │ ┌──────┬──────┬──────┬──────┬──────┬──────┬──────────┐  │  │
│ │ │이름  │이메일│상태  │역할  │가입일│최근접│  액션    │  │  │
│ │ ├──────┼──────┼──────┼──────┼──────┼──────┼──────────┤  │  │
│ │ │admin │a@b.c │🟢활성│admin │03-01 │04-02 │[비활성화]│  │  │
│ │ │user1 │u@b.c │🟢활성│trade │03-05 │04-01 │[권한↑]  │  │  │
│ │ │viewer│v@b.c │🔴비활│viewer│03-10 │03-15 │[활성화] │  │  │
│ │ └──────┴──────┴──────┴──────┴──────┴──────┴──────────┘  │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                              │
│ === DLQ 관리 선택 시 ===                                      │
│ ┌─ AdminDLQTab ───────────────────────────────────────────┐  │
│ │ Stats Cards (4col):                                     │  │
│ │ [Total: 45] [Pending: 12 🟡] [Abandoned: 3 🔴] [Retry: 8 🔵]│
│ │ ┌────┬──────┬──────┬────────┬──────┬──────┬──────┬────┐ │  │
│ │ │ ☐  │  ID  │ Type │ Error  │ Cat  │Retry │Status│Time│ │  │
│ │ ├────┼──────┼──────┼────────┼──────┼──────┼──────┼────┤ │  │
│ │ │ ☑  │ d-01 │order │timeout │trade │  3   │pend  │2m  │ │  │
│ │ │ ☐  │ d-02 │crawl │parse   │data  │  5   │aband │1h  │ │  │
│ │ └────┴──────┴──────┴────────┴──────┴──────┴──────┴────┘ │  │
│ │ [선택 항목 재실행] [새로고침]                              │  │
│ └─────────────────────────────────────────────────────────┘  │
│                                                              │
│ === 유지보수 선택 시 ===                                      │
│ ┌─ AdminMaintenanceTab ───────────────────────────────────┐  │
│ │ ┌─ 캐시 관리 ──────┐ ┌─ ES 동기화 ─────┐               │  │
│ │ │ Redis 캐시 + 세션 │ │ 증분 동기화 트리거│               │  │
│ │ │ 전체 삭제          │ │ (크롤러 5분마다)  │               │  │
│ │ │ ⚠ 확인 다이얼로그  │ │ [동기화 실행]    │               │  │
│ │ │ [캐시 플러시]      │ │                  │               │  │
│ │ └──────────────────┘ └──────────────────┘               │  │
│ │ ┌─ AdminConfigTab ──────────────────────────────────┐    │  │
│ │ │ Log Level:    [DEBUG ▼]  [저장]                    │    │  │
│ │ │ Rate Limit:   [ON 🟢]    [저장]                    │    │  │
│ │ │ Maintenance:  [OFF ⚪]   [저장]                    │    │  │
│ │ │ [전체 저장] (dirty fields 표시)                     │    │  │
│ │ └──────────────────────────────────────────────────┘    │  │
│ │ ┌─ 🔴 Danger Zone ─────────────────────────────────┐    │  │
│ │ │ 긴급 봇 정지 + 유지보수 모드 활성화                 │    │  │
│ │ │ ⚠ 모든 실행 중인 봇 즉시 중단                      │    │  │
│ │ │ [긴급 정지] (확인 다이얼로그 필수)                  │    │  │
│ │ └──────────────────────────────────────────────────┘    │  │
│ └─────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

#### Mega-Tab → 서브탭 상세 매핑

| Mega-Tab | 컴포넌트 | Lazy | API 훅 (Query) | API 훅 (Mutation) |
|----------|----------|------|----------------|-------------------|
| 시스템 헬스 | `SystemHealthDashboard` + `CircuitBreakerPanel` | ✗ | `useMetricsSummary()` (5s), `useAdminHealth()` (10s), `useSystemConnections()` (10s), `useSystemAlerts({limit:10})` (15s), `useBotStatus()` (10s), `useCircuitBreakerStatus()` (5s), `useCircuitBreakerEvents({limit:50})`, `useTradingLockStatus()` (10s) | `useForceOpenCircuitBreaker()`, `useResetCircuitBreaker()`, `useResetAllCircuitBreakers()`, `useSetTradingLock()` |
| 사용자 관리 | `AdminUsersTab` | ✓ | `useAdminUsers(search)` (30s) | `useUpdateUserRole({userId, data})` |
| DLQ 관리 | `AdminDLQTab` | ✓ | `useDLQTasks()` (staleTime:10s, refetch:15s) | `useReplayDLQ(taskIds[])` |
| 유지보수 | `AdminMaintenanceTab` + `AdminConfigTab` | ✓ | *(없음 — mutation only)* | `useFlushCache()`, `useTriggerESSync()`, `useMaintenanceMode()`, `useUpdateConfig({key, value})` |

#### 인터랙션

```
1. Auto-refresh 토글
   → ON: 모든 시스템 훅 refetchInterval 활성화 (5s~15s)
   → OFF: 수동 새로고침만

2. Circuit Breaker 조작
   → "Force Open" → 확인 다이얼로그 → useForceOpenCircuitBreaker.mutate(name)
   → "Reset" → useResetCircuitBreaker.mutate(name)
   → "Reset All" → useResetAllCircuitBreakers.mutate()
   → 성공 시: invalidate(['circuit-breaker']) + toast

3. Trading Lock 토글
   → useSetTradingLock.mutate({action: 'lock'|'unlock', reason})
   → 잠금 시 이유 입력 필수 → 전체 매매 중단

4. 사용자 역할 변경
   → [권한↑/↓] → useUpdateUserRole({userId, data: {is_superuser}})
   → [활성화/비활성화] → useUpdateUserRole({userId, data: {is_active}})
   → 성공 시: invalidate(['admin', 'users']) + toast

5. DLQ 재실행
   → 체크박스 다중 선택 → [선택 항목 재실행]
   → useReplayDLQ.mutate(selectedIds)
   → 성공 시: invalidate(['admin', 'dlq']) + toast

6. 캐시 플러시
   → useFlushCache.mutate() → ⚠ AlertDialog 확인 필수
   → Redis 전체 캐시 + 세션 삭제 → 사용자 재로그인 필요 경고

7. 긴급 정지
   → useMaintenanceMode.mutate() → ⚠ AlertDialog 2단계 확인
   → 모든 봇 즉시 중단 + maintenance_mode 활성화
```

#### 보호 로직

```
- RequireScope('admin') 래핑 — admin이 아닌 사용자 접근 시 403 페이지
- Trading Lock 해제 시 reason 입력 강제
- Danger Zone 작업은 모두 AlertDialog 확인 필수
- DLQ abandoned 상태 태스크는 재실행 전 경고 표시
```

---

### 5.12 Status Page

**경로**: `/status` (또는 Settings > 연동 > 시스템상태에서 접근) | **구조**: 단일 페이지

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 🛡️ 시스템 상태                   Last updated: 2s ago       │
├──────────────────────────────────────────────────────────────┤
│ Overall Status: ✅ 정상 운영 중 (또는 ⚠ 일부 장애 / 🔴 장애) │
├──────────────────────────────────────────────────────────────┤
│ Service Grid (3col)                                          │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐                      │
│ │ 🟢 API    │ │ 🟢 DB     │ │ 🟢 Redis  │                      │
│ │ Backend   │ │ Database  │ │ Cache     │                      │
│ ├──────────┤ ├──────────┤ ├──────────┤                      │
│ │ 🟢 ES     │ │ 🟡 KIS    │ │ 🟢 WS     │                      │
│ │Elasticsrc │ │ degraded │ │WebSocket │                      │
│ ├──────────┤ ├──────────┤ ├──────────┤                      │
│ │ 🟢 Bot    │ │ 🔴Crawler │ │          │                      │
│ │TradingBot │ │ disconn  │ │          │                      │
│ └──────────┘ └──────────┘ └──────────┘                      │
├──────────────────────────────────────────────────────────────┤
│ Active Connections: DB pool 5/20 | Redis 12 | WS 🟢 | TCP 45│
├──────────────────────────────────────────────────────────────┤
│ System Alerts (최근 20건)                                     │
│ 🔴 [DB] Connection timeout          2min ago                 │
│ 🟡 [KIS] Rate limit approaching     10min ago                │
│ 🔵 [BOT] Strategy started           15min ago                │
│ Version: v3.14.0                                             │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동

| Hook | staleTime | refetchInterval | 용도 |
|------|-----------|-----------------|------|
| `useSystemConnections()` | 10s | 30s | DB pool, Redis clients, TCP, Bot 연결 |
| `useSystemAlerts({limit:20})` | 15s | 60s | 최근 시스템 알림 |
| `useSystemVersion()` | 5m | — | 버전 정보 |

**Store**: `useAllServices()` from `connection-store` — 8개 서비스 상태 (backend, database, redis, elasticsearch, kisApi, websocket, tradingBot, crawler)

**상태 변환**: `ConnectionStatus → ServiceStatus` (connected→🟢, degraded→🟡, checking→🟢, disconnected→🔴)

---

### 5.13 Bot Page (Standalone)

**경로**: `/bot` → 리다이렉트 `/strategy?tab=bot` | **내장 위치**: Strategy §5.6 `bot` 서브탭

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 🤖 봇 관리                                      [새로고침]   │
├──────────────────────────────────────────────────────────────┤
│ ⚠ 봇 연결 끊김 (useServiceStatus('tradingBot') 기반)         │
│ ⚠ 모드 확인 실패 (useBotMode 에러 시)                        │
├──────────────────────────────────────────────────────────────┤
│ Status Cards (4col)                                          │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐        │
│ │ 상태      │ │ 거래 모드 │ │ Uptime   │ │ 활성전략  │        │
│ │ 🟢 실행중 │ │ 📋 Paper  │ │ 3h 45m   │ │ 3개      │        │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘        │
├──────────────────────────────────────────────────────────────┤
│ Control Panel                                                │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ [▶ 시작]   [■ 정지]   [🔄 모드 전환: Paper → Live]       │ │
│ │ ⚠ Live 모드 전환 시 확인 다이얼로그                        │ │
│ │ "실제 자금이 사용됩니다. 계속하시겠습니까?"                  │ │
│ └──────────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────────┤
│ Risk Guardrails (봇 실행 중일 때만 표시)                       │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ 일일 손실 한도: -3.0%  │  최대 낙폭: -5.0%               │ │
│ │ 건당 손실 한도: -1.5%  │  최대 오픈 포지션: 10            │ │
│ │ 감성 임계값: 0.3       │                                  │ │
│ └──────────────────────────────────────────────────────────┘ │
├──────────────────────────────────────────────────────────────┤
│ Recent Activity Log (최근 15건)                               │
│ ℹ [10:23] Strategy 'momentum_1' started                      │
│ ⚠ [10:15] Position size limit reached for 005930             │
│ 🔴[10:02] Order rejected: insufficient balance               │
│ ℹ [09:58] Bot started in paper mode                          │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동

| Hook | refetchInterval | 용도 |
|------|-----------------|------|
| `useBotStatus()` | 30s | 상태, 실행시간, 활성 전략 수 |
| `useBotMode()` | 10s | 현재 거래 모드 (live/paper) |
| `useBotSentiment()` | — | 감성 데이터 |
| `useBotRiskStatus()` | — | 리스크 가드레일 설정값 |
| `useRecentLogs({limit:15})` | 5s (활성 시) | 최근 활동 로그 |
| `useStartBot()` | mutation | 봇 시작 |
| `useStopBot()` | mutation | 봇 정지 |
| `useSetBotMode()` | mutation | 모드 전환 (paper↔live) |

---

### 5.14 Journal Page (Standalone)

**경로**: `/journal` → 리다이렉트 `/strategy?tab=tools` | **내장 위치**: Strategy §5.6 `tools` 서브탭

#### 레이아웃 (2 탭)

```
┌──────────────────────────────────────────────────────────────┐
│ 📝 매매 일지                         [노트] [매매 기록]       │
├──────────────────────────────────────────────────────────────┤
│ === 노트 탭 ===                                               │
│ ┌─ 노트 작성 폼 ──────────────────────────────────────────┐  │
│ │ 제목: [________________] (max 200)                       │  │
│ │ 종목: [🔍 종목 검색 (optional)]  유형: [stock ▼]         │  │
│ │ 내용: [________________________] (max 10000)             │  │
│ │ 태그: [tag1 ×] [tag2 ×] [+ 추가]                        │  │
│ │ [저장]                                                   │  │
│ └──────────────────────────────────────────────────────────┘  │
│ 요약: 📌 고정 3건 | 📬 미읽음 5건                              │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐                      │
│ │ 📌 제목1  │ │ 제목2     │ │ 제목3     │                      │
│ │ [stock]🔵│ │ [idea]🟢 │ │ [trade]🟡│                      │
│ │ 삼성전자  │ │           │ │ SK하이닉스│                      │
│ │ 내용...   │ │ 내용...   │ │ 내용...   │                      │
│ │ [편집][📌][🗄][🗑]│ │ [편집][📌][🗄][🗑]│ │ ... │              │
│ └──────────┘ └──────────┘ └──────────┘                      │
│                                                              │
│ === 매매 기록 탭 ===                                          │
│ ┌─ 매매 기록 폼 ──────────────────────────────────────────┐  │
│ │ 종목: [🔍 필수] 방향: [BUY/SELL] 수량: [___] 가격: [___]│  │
│ │ 전략: [_________] 메모: [_______________]                │  │
│ │ [기록]                                                   │  │
│ └──────────────────────────────────────────────────────────┘  │
│ ┌──────┬──────┬──────┬────┬────┬──────┬──────┬──────┐       │
│ │ 날짜 │ 종목 │방향  │수량│가격│ 전략 │ PnL  │상태  │       │
│ ├──────┼──────┼──────┼────┼────┼──────┼──────┼──────┤       │
│ │04-01 │삼성전│ BUY🟢│ 10 │72k │모멘텀│+120k│open  │       │
│ │03-28 │SK하이│SELL🔴│  5 │180k│평균회│ -30k│closed│       │
│ └──────┴──────┴──────┴────┴────┴──────┴──────┴──────┘       │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동

| Hook | 용도 | Mutation 후 invalidation |
|------|------|------------------------|
| `useNotes()` | 노트 목록 | — |
| `useNoteSummary()` | 고정/미읽음 카운트 | — |
| `useCreateNote()` | 노트 생성 | `['journal', 'notes']`, `['journal', 'notes', 'summary']` |
| `useUpdateNote()` | 노트 수정 | `['journal', 'notes']` |
| `useDeleteNote()` | 노트 삭제 | `['journal', 'notes']`, `['journal', 'notes', 'summary']` |
| `useTogglePinNote()` | 고정/해제 | `['journal', 'notes']`, `['journal', 'notes', 'summary']` |
| `useArchiveNote()` | 보관 | `['journal', 'notes']`, `['journal', 'notes', 'summary']` |
| `useJournalEntries()` | 매매 기록 목록 | — |
| `useCreateJournalEntry()` | 매매 기록 | `['journal', 'entries']` |
| `useUpdateJournalEntry()` | 기록 수정 (메모, 상태, 실현PnL) | `['journal', 'entries']` |
| `useDeleteJournalEntry()` | 기록 삭제 | `['journal', 'entries']` |
| `useStockNames(symbols)` | 종목명 resolve | — |

---

### 5.15 Paper Trading Page (Standalone)

**경로**: `/paper` → 리다이렉트 `/strategy?tab=paper` | **내장 위치**: Strategy §5.6 `paper` 서브탭

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ 📊 모의투자 대시보드   [Paper 🟢] [Running 🟢] [새로고침]    │
├──────────────────────────────────────────────────────────────┤
│ ⚠ 봇이 실행 중이지 않습니다 (봇 정지 시만 표시)               │
├──────────────────────────────────────────────────────────────┤
│ Account Overview (4col)                                      │
│ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐        │
│ │ 총 자산   │ │ 현금 잔고 │ │미실현 PnL│ │총 수익률  │        │
│ │₩10,500,00│ │₩3,200,000│ │ +₩300,00│ │ +5.2%    │        │
│ └──────────┘ └──────────┘ └──────────┘ └──────────┘        │
├──────────────────────────────────────────────────────────────┤
│ Positions Table                                              │
│ ┌──────┬────┬──────┬──────┬──────┬──────┐                   │
│ │ 종목 │수량│평균가│현재가│미실현│ PnL% │                   │
│ ├──────┼────┼──────┼──────┼──────┼──────┤                   │
│ │삼성전│ 10 │72,000│74,500│+25,0│+3.5% │                   │
│ │SK하이│  5 │180,0│175,0│-25,0│-2.8% │                   │
│ └──────┴────┴──────┴──────┴──────┴──────┘                   │
├──────────────────────────────────────────────────────────────┤
│ Trade Journal (페이징: 20건/페이지)  [◄ Prev] [Next ►]       │
│ ┌──────┬──────┬──────┬────┬────┬──────┐                     │
│ │ 시간  │ 행동 │ 종목 │수량│가격│ 사유  │                     │
│ ├──────┼──────┼──────┼────┼────┼──────┤                     │
│ │10:23 │ BUY  │삼성전│ 10 │72k │모멘텀│                     │
│ │09:45 │ SELL │현대차│  3 │220k│손절  │                     │
│ └──────┴──────┴──────┴────┴────┴──────┘                     │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동

| Hook | refetchInterval | 용도 |
|------|-----------------|------|
| `useAccountBalance()` | — | 초기 잔고 기준 |
| `useBotDirectStatus()` | 5s | 모드, 총자산, 잔고 |
| `useBotPositions()` | 5s | 포지션 목록 + 합계 |
| `useBotJournal({limit:20, offset})` | — | 매매 기록 (페이징) |
| `useStockNames(allSymbols)` | — | 종목명 resolve |

---

### 5.16 Rebalance Page (Standalone)

**경로**: 내장 위치 — Portfolio §5.5 `dividend-rights` 서브탭

#### 레이아웃

```
┌──────────────────────────────────────────────────────────────┐
│ ⚖️ 포트폴리오 리밸런싱                                        │
│ "목표 비중에 맞게 포트폴리오를 자동 조정합니다"                  │
├──────────────────────────────────────────────────────────────┤
│ 계좌번호: [________________]                                  │
├──────────────────────────────────────────────────────────────┤
│ 목표 배분                                                    │
│ ┌──────────┬──────────┬────────┐                             │
│ │ 종목 (필수)│목표 비중% │        │                             │
│ ├──────────┼──────────┼────────┤                             │
│ │ 005930   │   40%    │ [삭제] │                             │
│ │ 000660   │   30%    │ [삭제] │                             │
│ │ 035420   │   30%    │ [삭제] │                             │
│ └──────────┴──────────┴────────┘                             │
│ [+ 종목 추가]  [포트폴리오에서 불러오기]                       │
│ 총 비중: 100% ✅ (≠100% 시 🔴)                               │
│ [리밸런싱 미리보기]                                            │
├──────────────────────────────────────────────────────────────┤
│ Preview Results (미리보기 실행 후 표시)                         │
│ ┌──────┬──────┬────┬──────┬──────┐                           │
│ │ 종목 │방향  │수량│현재 %│목표 %│                           │
│ ├──────┼──────┼────┼──────┼──────┤                           │
│ │삼성전│ BUY  │  5 │ 35%  │ 40%  │                           │
│ │SK하이│ SELL │  2 │ 35%  │ 30%  │                           │
│ └──────┴──────┴────┴──────┴──────┘                           │
│ [실행] (⚠ 확인 다이얼로그)                                    │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동

| Hook | 용도 |
|------|------|
| `useRebalance()` | 미리보기 + 실행 (POST mutation) |
| `usePortfolioSummary()` | "포트폴리오에서 불러오기" 시 현재 포지션 로드 |
| `useStockNames(symbols)` | 종목명 resolve |

---

### 5.17 Reports Page (Standalone)

**경로**: `/reports` → 리다이렉트 `/portfolio?tab=reports` | **내장 위치**: Portfolio §5.5 `reports` 서브탭

#### 레이아웃 (3 탭)

```
┌──────────────────────────────────────────────────────────────┐
│ 📊 리포트                  [손익 캘린더] [내보내기] [수수료]   │
├──────────────────────────────────────────────────────────────┤
│ === 손익 캘린더 탭 ===                                        │
│ [◄] 2026 [►]  [새로고침]                                     │
│ ┌──────────────────────────────────────────────────────────┐ │
│ │ PnL Calendar Heatmap                                     │ │
│ │ Mon Tue Wed Thu Fri                                      │ │
│ │ ┌──┐┌──┐┌──┐┌──┐┌──┐                                   │ │
│ │ │🟢││🔴││🟢││  ││🟡│  Jan                               │ │
│ │ │+3││-1││+5││  ││+1│                                    │ │
│ │ └──┘└──┘└──┘└──┘└──┘                                   │ │
│ │ 색상 강도: PnL 크기에 비례, 거래 수 표시                    │ │
│ └──────────────────────────────────────────────────────────┘ │
│                                                              │
│ === 내보내기 탭 ===                                           │
│ Export Center                                                │
│ ┌──────────────────┬──────────┬──────────┐                   │
│ │ 데이터 유형       │ 형식     │ 액션     │                   │
│ ├──────────────────┼──────────┼──────────┤                   │
│ │ 📋 주문 내역      │ CSV/Excel│ [내보내기]│                   │
│ │ 💹 거래 내역      │ CSV/Excel│ [내보내기]│                   │
│ │ 📊 포지션 현황    │ CSV/Excel│ [내보내기]│                   │
│ │ 💰 포트폴리오     │ CSV/Excel│ [내보내기]│                   │
│ │ 📈 손익 리포트    │ CSV/Excel│ [내보내기]│                   │
│ └──────────────────┴──────────┴──────────┘                   │
│ + 기간 필터: [시작일] ~ [종료일], 종목 필터                    │
│                                                              │
│ === 수수료 탭 ===                                             │
│ Fee breakdown by category + monthly comparison charts         │
└──────────────────────────────────────────────────────────────┘
```

#### API 연동

| Hook | 용도 |
|------|------|
| `usePnLCalendar(year)` | 연간 일별 PnL 히트맵 데이터 |
| `useExportOrders()` | 주문 내역 내보내기 (mutation) |
| `useExportTrades()` | 거래 내역 내보내기 (mutation) |
| `useExportPositions()` | 포지션 현황 내보내기 (mutation) |
| `useExportPortfolio()` | 포트폴리오 스냅샷 내보내기 (mutation) |
| `useExportPnL()` | 손익 리포트 내보내기 (mutation) |

#### Export mutation 파라미터

| Mutation | 파라미터 | 출력 |
|----------|---------|------|
| `useExportOrders()` | `{format?, symbols?, date_from?, date_to?}` | 주문 파일 다운로드 |
| `useExportTrades()` | `{format?, symbols?, date_from?, date_to?}` | 거래 파일 다운로드 |
| `useExportPositions()` | `{format?, symbols?}` | 포지션 파일 다운로드 |
| `useExportPortfolio()` | `{format?}` | 포트폴리오 스냅샷 다운로드 |
| `useExportPnL()` | `{format?, period, date_from?, date_to?}` | PnL 리포트 다운로드 |

---

### 5.18 에러/로딩 페이지

#### error.tsx (글로벌 에러 바운더리)

```
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│              🔴 (빨간 원형 아이콘)                             │
│                                                              │
│           문제가 발생했습니다                                   │
│                                                              │
│     예기치 않은 오류가 발생했습니다.                             │
│     다시 시도하거나 대시보드로 돌아가세요.                       │
│                                                              │
│     Error ID: a1b2c3d4 (digest, mono font)                   │
│                                                              │
│     [다시 시도]  [대시보드로 돌아가기]                           │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

- Props: `{ error: Error & { digest?: string }, reset: () => void }`
- "다시 시도" → `reset()` (에러 바운더리 리셋)
- "대시보드로 돌아가기" → `<Link href="/dashboard">`
- 비프로덕션: `console.error(error)` 로깅

#### not-found.tsx (404)

```
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│              404 (초대형, opacity 20%)                         │
│                                                              │
│        페이지를 찾을 수 없습니다                                │
│                                                              │
│  찾으시는 페이지가 존재하지 않거나 이동되었습니다                │
│                                                              │
│        [대시보드로 돌아가기]                                    │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

#### loading.tsx (스켈레톤 로더)

```
┌──────────────────────────────────────────────────────────────┐
│ ████████████████ (h8)   ██████████ (h4)   animate-pulse      │
├──────────────────────────────────────────────────────────────┤
│ Cards Row (4col)                                             │
│ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐                        │
│ │██████│ │██████│ │██████│ │██████│                        │
│ │██████│ │██████│ │██████│ │██████│                        │
│ └──────┘ └──────┘ └──────┘ └──────┘                        │
├──────────────────────────────────────────────────────────────┤
│ Main + Sidebar                                               │
│ ┌────────────────────────────┬──────────────────┐            │
│ │████████████████████████████│ ████████████████ │            │
│ │████████████████████████████│ ████████████████ │            │
│ │████████████████████████████│ ████████████████ │            │
│ │████████████████████████████│ ████████████████ │            │
│ │                            │ ████████████████ │            │
│ └────────────────────────────┴──────────────────┘            │
└──────────────────────────────────────────────────────────────┘
```

- CSS `animate-pulse` 클래스 기반 펄스 애니메이션
- 4개 카드 스켈레톤 + 메인/사이드바 스켈레톤

---

## 6. 리다이렉트 라우트

| 경로 | 목적지 | 설명 |
|------|--------|------|
| `/` | `/dashboard` | 루트 리다이렉트 |
| `/bot` | `/strategy?tab=bot` | 봇 페이지 → 전략 봇 탭 |
| `/journal` | `/strategy?tab=tools` | 매매일지 → 전략 도구 탭 |
| `/paper` | `/strategy?tab=paper` | 모의투자 → 전략 모의투자 탭 |
| `/reports` | `/portfolio?tab=reports` | 리포트 → 포트폴리오 리포트 탭 |

---

## 7. WebSocket 연동

### 연결 설정

| 항목 | 값 |
|------|-----|
| URL | `ws://localhost:28001/api/v1/ws/market-data` |
| 재연결 | Exponential backoff (1s → 2s → 4s → ... → 30s max, 최대 10회) |
| Provider | `SocketProvider` (providers.tsx) |

### 채널

| 채널 | 데이터 | 갱신 주기 |
|------|--------|-----------|
| `quote:{symbol}` | 실시간 시세 | 1-2s |
| `orderbook:{symbol}` | 호가 | Real-time |
| `overseas_price` | 해외주식 실시간 | Delayed |
| `futures_option` | 선물옵션 실시간 | Real-time |
| `portfolio` | 포트폴리오 변경 | On change |
| `alerts` | 알림 트리거 | On trigger |

### 페이지별 WebSocket 사용

| 페이지 | 이벤트 훅 | 스트림 훅 |
|--------|-----------|-----------|
| Terminal | `useOrderWebSocket()` | `useStockPriceStream(symbol)` |
| Portfolio | `usePositionWebSocket()`, `useAccountWebSocket()` | `useSocket()` |
| Market | - | `useStockPriceStream(symbols)` |
| Dashboard | - | (realtime-store 간접 사용) |

### 이벤트 처리 패턴

```
WebSocket 이벤트 수신
  → handleOrderEvent / handlePositionEvent
    → React Query invalidateQueries (positions, orders, balance)
    → Zustand store 업데이트 (trading-store, realtime-store)
    → UI 알림 (addNotification via ui-store)
```

### 연결 상태 표시

| 컴포넌트 | 위치 | 소스 |
|----------|------|------|
| `ConnectionStatusBanner` | main 상단 | `useServiceStatus('websocket')` |
| Sidebar 하단 | Sidebar | `useServiceStatus('websocket')` |
| Topbar 배지 | Topbar | `useRealtimeStore().connected` |

> ⚠️ `useStockPriceStream().isConnected` 등 로컬 상태를 UI에 직접 표시하지 않음 — `connection-store`의 `useServiceStatus('websocket')`만 사용 (FE 규칙)

---

## 8. 상태 관리 (Zustand)

### 8개 Store

| Store | 핵심 상태 | Middleware | 사용 페이지 |
|-------|----------|------------|-------------|
| `auth-store` | user, scopes, isAuthenticated | devtools, immer | 전체 (인증) |
| `trading-store` | selectedSymbol, orderForm, positions, tradingMode | persist, devtools, immer | Terminal, Dashboard, Market |
| `realtime-store` | connected, prices, orderBooks, subscribedSymbols | devtools, immer | Terminal, Dashboard, Portfolio |
| `ui-store` | sidebarCollapsed, theme, notifications, unreadCount | persist, devtools, immer | Layout, Terminal |
| `connection-store` | services (8개: backend, db, redis, es, kis, ws, bot, crawler) | devtools, immer | Layout, Market, Portfolio |
| `user-settings-store` | oneClickTrading, defaultQty, theme, risk management | persist | Settings, Terminal |
| `optimization-store` | currentTask, isRunning, progress, results, parameterRanges | devtools | Strategy |
| `theme-store` | theme, density, chartColorScheme, fontSize, reduceMotion | persist, devtools | Settings, Layout |

---

## 9. React Query 설정

```typescript
// query-client.ts
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,          // 1분 fresh
      gcTime: 5 * 60_000,         // 5분 캐시
      retry: 1,
      retryDelay: (n) => Math.min(1000 * 2 ** n, 30000),
      refetchOnWindowFocus: false,
    },
    mutations: {
      retry: 0,
    },
  },
});
```

### Hook별 staleTime 커스텀

| staleTime | Hook 예시 |
|-----------|-----------|
| 5s | `useOpenOrders()` |
| 10s | `useAccountBalance()`, `usePositions()` |
| 30s | `useOrderHistory()`, `useLatestNews()`, `useCrawlerRecommendations()` |
| 5분 | `useStockNames()` |
| 기본(1분) | 대부분의 hooks |

---

## 10. API 연동 매트릭스

### 페이지 × API 소스 매트릭스

| 페이지 | Backend REST | KIS API | LS API | WebSocket | Zustand |
|--------|-------------|---------|--------|-----------|---------|
| Dashboard | 5 | 3 | 2 | (간접) | 3 |
| Terminal | 22 | 18 | - | 3 | 4 |
| Intelligence | 8 | - | - | - | - |
| Market | 11 | 13 | - | 1 | 3 |
| Portfolio | 6 | 3 | - | 3 | 3 |
| Strategy | 8 | 5 | 2 | - | 1 |
| Recommendations | 10 | 5 | - | - | 1 |
| Prediction | 5 | - | - | - | - |
| Settings | 6 | - | - | - | 2 |
| **합계** | **~81** | **~47** | **~4** | **~7** | **~17** |

### Lazy Loading 전략

| 대상 | 조건 | 패턴 |
|------|------|------|
| OverseasTradingPanel | 해외 탭 활성화 시 | `dynamic(() => import(...), { ssr: false })` |
| DerivativesTradingPanel | 파생 탭 활성화 시 | 동일 |
| BondsTradingPanel | 채권 탭 활성화 시 | 동일 |
| LsTerminalEnhanced | LS터미널 탭 활성화 시 | 동일 |
| LsDataPanel | LS데이터 탭 활성화 시 | 동일 |
| Intelligence tabs | 각 서브탭 활성화 시 | 동일 |
| Chart 컴포넌트 | 차트 영역 진입 시 | `CardSkeleton` fallback |

### 종목명 표시 규칙 (FE-06)

```tsx
// ✅ 모든 종목 표시 시 반드시 사용
import { formatStockLabel } from '@/lib/utils';
import { useStockNames } from '@/lib/hooks/use-queries';

const { data: nameMap } = useStockNames(symbols);
<span>{formatStockLabel(nameMap?.[symbol], symbol)}</span>
// 출력: "삼성전자(005930)"

// ❌ 금지 패턴
<span>{symbol}</span>
```

---

## Related Docs

- [FRONTEND_FUNCTION_LIST.md](FRONTEND_FUNCTION_LIST.md) — 프론트엔드 아키텍처 요약 (138 컴포넌트, 465 hooks)
- [API_FUNCTION_LIST.md](API_FUNCTION_LIST.md) — 678 엔드포인트 목록
- [API_REFERENCE_FRONTEND.md](API_REFERENCE_FRONTEND.md) — TypeScript 인터페이스 명세
- [DevelopingRule.md](DevelopingRule.md) — §12 프론트엔드 규칙

---

## 11. Backend API 상세 활용 매핑

> 프론트엔드에서 사용하는 모든 Backend REST API의 Hook 상세 명세  
> **총 ~312 Queries + ~68 Mutations = 380 Hooks** (17개 파일)

### 11.1 Stock API (`use-stock-queries.ts` — 8 queries)

#### `useStockNames(symbols, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `stockApi.getStockSummaries(symbols)` → `POST /api/v1/stocks/summary?symbols=...` |
| **Params** | `symbols: string[]` |
| **queryKey** | `['stock-names', symbols.slice().sort().join(',')]` |
| **staleTime** | `300,000ms` (5분) |
| **enabled** | `symbols.length > 0` |
| **Returns** | `Record<string, string>` — `{symbol: name}` 맵 |
| **select** | `s.symbol → s.name || s.symbol` 변환 |
| **사용** | **전체 페이지** — FE-06 종목명 표시 규칙 (`formatStockLabel`) |

#### `useStockHistory(symbol, timeframe?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `stockApi.getStockPrices(symbol, limit, timeframe)` → `POST /api/v1/market-data/historical` |
| **Params** | `symbol: string`, `timeframe: string = 'D'` |
| **queryKey** | `['stocks', symbol, 'history', timeframe]` |
| **staleTime** | `10,000ms` |
| **enabled** | `!!symbol` |
| **limit** | `CHART_LIMITS` 맵: `{1m:500, 5m:500, 15m:400, 30m:300, 1h:300, D:10000, W:5000, M:2000}` |
| **Returns** | `CandleResponse[]` |
| **사용** | Terminal (SmartChart), Intelligence (CandlestickMiniChart) |

#### `useSearchSymbolMappings(query, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `stockApi.searchSymbolMappings(query)` → `GET /api/v1/stocks/mappings/search?q=...&limit=20` |
| **queryKey** | `['stocks', 'mappings', query]` |
| **staleTime** | `600,000ms` (10분) |
| **enabled** | `query.length >= 1` |
| **Returns** | `SymbolMappingListResponse` |
| **사용** | Terminal (StockSymbolCombobox) |

#### `useSearchStocks(query, limit?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `stockApi.search(query, limit)` → `GET /api/v1/stocks/search?query=...&limit=...` |
| **Params** | `query: string`, `limit: number = 10` |
| **queryKey** | `['search', 'stocks', query, limit]` |
| **staleTime** | `60,000ms` |
| **enabled** | `query.length > 0` |
| **Returns** | `SearchResult[]` |
| **사용** | Intelligence (`debouncedQuery.length >= 1 && activeTab !== 'news'`) |

#### `useFinancials(symbol, period?, limit?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `stockApi.getFinancials(symbol, period, limit)` → `GET /api/v1/stocks/{symbol}/financials?report_type=...&limit=...` |
| **Params** | `period: 'QUARTERLY'|'ANNUAL' = 'QUARTERLY'`, `limit = 8` |
| **queryKey** | `['stocks', symbol, 'financials', period]` |
| **staleTime** | `300,000ms` |
| **사용** | Recommendations, Strategy (new) |

#### `useDisclosures(symbol, days?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `stockApi.getDisclosures(symbol, days)` → `GET /api/v1/stocks/{symbol}/disclosures?limit=50` |
| **Params** | `days = 30` |
| **queryKey** | `['stocks', symbol, 'disclosures']` |
| **staleTime** | `300,000ms` |
| **사용** | Recommendations (`symbol, 90`), Intelligence (DisclosureTimeline) |

#### `useCorporateActions(symbol, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `GET /api/v1/stocks/{symbol}/corporate-actions?limit=50` |
| **queryKey** | `['stocks', symbol, 'corporate-actions', undefined]` |
| **staleTime** | `300,000ms` |
| **사용** | Intelligence (DisclosureTimeline) |

#### `useEarningsSummary(symbol, year, quarter, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `GET /api/v1/stocks/{symbol}/earnings-summary?year=...&quarter=...` |
| **queryKey** | `['stocks', symbol, 'earnings-summary', year, quarter]` |
| **staleTime** | `300,000ms` |
| **사용** | Intelligence |

### 11.2 Trading API (`use-trading-queries.ts` — 9 queries + 14 mutations)

#### Queries

##### `useAccountBalance(opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `accountApi.getBalance(accountNumber)` → `GET /api/v1/account/{accountNumber}/balance` |
| **queryKey** | `['trading', 'balance', accountNumber]` |
| **staleTime** | `10,000ms` |
| **refetchInterval** | `30,000ms` (bg=false) |
| **enabled** | `!!accountNumber` (from `useUserSettingsStore`) |
| **Returns** | `AccountBalanceResponse` |
| **사용** | Dashboard (StatCard: 총자산/가용현금), Portfolio |

##### `useOpenOrders(opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `tradingApi.getOrders({ status: 'PENDING' })` → `GET /api/v1/trading/orders?status=PENDING` |
| **queryKey** | `['trading', 'orders', 'open']` |
| **staleTime** | `5,000ms` |
| **refetchInterval** | `10,000ms` (bg=false) |
| **Returns** | `OrderResponse[]` |
| **사용** | Terminal (주문 테이블 — 미체결 탭) |

##### `useOrderHistory(limit?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `tradingApi.getOrders({ limit })` → `GET /api/v1/trading/orders?limit=...` |
| **Params** | `limit: number = 100` |
| **queryKey** | `['trading', 'orders', 'history', limit]` |
| **staleTime** | `30,000ms` |
| **사용** | Terminal (전체 주문내역), Dashboard (`limit=5, refetchInterval: 30_000`) |

##### `useFilledOrders(limit?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `tradingApi.getOrders({ status: 'FILLED', limit })` → `GET /api/v1/trading/orders?status=FILLED&limit=...` |
| **Params** | `limit: number = 200` |
| **queryKey** | `['trading', 'orders', 'history', limit, 'filled']` |
| **staleTime** | `60,000ms` |
| **사용** | Dashboard (`limit=200` — 승률 계산: wins/total, Risk:Reward 비율) |

##### `usePositions(opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `accountApi.getPositions(accountNumber)` → `GET /api/v1/account/{accountNumber}/positions` |
| **queryKey** | `['trading', 'positions', accountNumber]` |
| **staleTime** | `10,000ms` |
| **refetchInterval** | `30,000ms` (bg=false) |
| **enabled** | `!!accountNumber` (from `useUserSettingsStore`) |
| **사용** | Terminal (포지션 테이블), Dashboard (포지션 알림), Portfolio (holdings 탭) |

##### `useJournalEntries(params?, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `tradingApi.getJournalEntries(params)` → `GET /api/v1/trading/journal?symbol=...&strategy=...` |
| **Params** | `{ symbol?: string; strategy?: string; limit?: number }` |
| **queryKey** | `['trading', 'journal', symbol, strategy]` |
| **staleTime** | `30,000ms` |
| **사용** | Strategy (tools > journal 서브탭) |

##### `useCalculateFees(request, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `calculatorApi.calculateFees(request)` → `POST /api/v1/trading/calculator/fees` |
| **queryKey** | `['calculator', 'fees', request]` |
| **staleTime** | `5,000ms` |
| **enabled** | `!!request` |
| **사용** | Terminal (수수료 계산기) |

##### `useCalculatePnL(request, opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `calculatorApi.calculateProfitLoss(request)` → `POST /api/v1/trading/calculator/profit-loss` |
| **queryKey** | `['calculator', 'pnl', request]` |
| **staleTime** | `5,000ms` |
| **enabled** | `!!request` |
| **사용** | Terminal (손익 계산기) |

##### `useFeeSchedule(opts?)`
| 항목 | 값 |
|------|-----|
| **API** | `calculatorApi.getFeeSchedule()` → `GET /api/v1/trading/calculator/fee-schedule` |
| **queryKey** | `['calculator', 'fee-schedule']` |
| **staleTime** | `300,000ms` |
| **사용** | Terminal |

#### Mutations (invalidation 체인)

| Hook | API | invalidation onSuccess |
|------|-----|----------------------|
| `usePlaceOrder()` | `POST /api/v1/trading/orders` | `['trading', 'orders']`, `accountBalance()`, `positions()`, `portfolio()` |
| `useCancelOrder()` | `DELETE /api/v1/trading/orders/{id}` | `['trading', 'orders']`, `accountBalance()`, `positions()`, `portfolio()` |
| `useModifyOrder()` | `PATCH /api/v1/trading/orders/{id}` | `openOrders()`, `orderHistory()` |
| `useCreateJournalEntry()` | `POST /api/v1/trading/journal` | `['trading', 'journal']` |
| `useDeleteJournalEntry()` | `DELETE /api/v1/trading/journal/{id}` | `['trading', 'journal']` |
| `useUpdateJournalEntry()` | `PATCH /api/v1/trading/journal/{id}` | `['trading', 'journal']` |
| `useValidateOrder()` | `POST /api/v1/trading/orders/validate` | (없음) |
| `useRebalance()` | `POST /api/v1/trading/rebalance` | `positions()`, `portfolio()`, `accountBalance()` |
| `useAccountSync()` | `POST /api/v1/account/sync` | `accountBalance()`, `positions()`, `portfolio()` |
| `useExportOrders()` | `GET /api/v1/export/orders` → Blob | (없음) |
| `useExportTrades()` | `GET /api/v1/export/trades` → Blob | (없음) |
| `useExportPositions()` | `GET /api/v1/export/positions` → Blob | (없음) |
| `useExportPortfolio()` | `GET /api/v1/export/portfolio` → Blob | (없음) |
| `useExportPnL()` | `GET /api/v1/export/pnl` → Blob | (없음) |

### 11.3 Market API (`use-market-queries.ts` — 20 queries + 2 mutations)

#### Queries

| Hook | Endpoint | queryKey | staleTime | enabled | 페이지별 호출 파라미터 |
|------|----------|----------|-----------|---------|---------------------|
| `useMarketOverview(opts?)` | `GET /api/v1/market/overview` | `['market', 'overview']` | 30s | — | Dashboard(`refetchInterval:30s`), Terminal(`enabled:bottomTab==='market'`), Intelligence(`refetchInterval:30s`), Market(`refetchInterval:30s`) |
| `useMarketGainers(limit,period,opts?)` | `GET /api/v1/market/gainers?limit=...&period=...` | `['market', 'gainers', limit, period]` | 30s | — | Terminal(`20,'1d',enabled:bottomTab==='market'&&sub==='gainers'`), Market(`50,stockPeriod,refetchInterval:30s`) |
| `useMarketLosers(limit,period,opts?)` | `GET /api/v1/market/losers?...` | `['market', 'losers', limit, period]` | 30s | — | Terminal(`20,'1d',enabled:sub==='losers'`), Market(`50,stockPeriod`) |
| `useMarketActive(limit,period,opts?)` | `GET /api/v1/market/active?...` | `['market', 'active', limit, period]` | 30s | — | Terminal(`20,'1d',enabled:sub==='active'`), Market(`50,stockPeriod`) |
| `useMarketStatus(opts?)` | `GET /api/v1/market/status` | `['market', 'status']` | 30s | — | Intelligence(`refetchInterval:60s`), Terminal(`refetchInterval:60s`), Sidebar |
| `useMarketSentiment(opts?)` | `GET /api/v1/market/sentiment` | `['market', 'sentiment']` | 60s | — | Dashboard(`staleTime:120s,refetchInterval:60s`), Intelligence(`refetchInterval:60s`), Market |
| `useMarketSectors(opts?)` | `GET /api/v1/market/sectors/performance` | `['market', 'sectors']` | 60s | — | Market(`enabled:activeTab==='sectors'`) |
| `useSectorRotation(opts?)` | `GET /api/v1/market/sectors/rotation` | `['market', 'sector-rotation']` | 60s | — | Market(`enabled:activeTab==='sectors'`) |
| `useVolatility(symbol,opts?)` | `GET /api/v1/market/volatility/{symbol}` | `['market', 'volatility', symbol]` | 30s | `!!symbol` | Terminal(TopBar: `staleTime:120s`), Intelligence(VolatilityBand) |
| `useMultiTimeframe(symbol,timeframes,opts?)` | `POST /api/v1/market/multi-timeframe` | `['market', 'multi-timeframe', symbol, timeframes]` | 30s | `!!symbol && timeframes.length>0` | Terminal(MTF탭), Intelligence(MultiTimeframePanel) |
| `useOrderBook(symbol,opts?)` | `GET /api/v1/market/orderbook/{symbol}` | `['market', 'orderbook', symbol]` | 5s | `!!symbol` | Terminal(`refetchInterval:3000`), Intelligence(OrderBookDepth) |
| `useCorrelationMatrix(symbols,opts?)` | `GET /api/v1/market/correlation-matrix?symbols=...` | `['market', 'correlation', symbols]` | 300s | `symbols.length>=2` | Portfolio(correlation 서브탭) |
| `useScanStocks(filters,limit?,opts?)` | `POST /api/v1/market/scanner?limit=...` | `['market', 'scanner', filters, limit]` | 30s | — | Intelligence(ScannerTab), Market(screener) |
| `useEconomicCalendar(start,end,cat?,opts?)` | `GET /api/v1/market/calendar` | `['market', 'calendar', start, end, cat]` | 300s | — | Intelligence(CalendarTab), Market(`enabled:activeTab==='calendar'`) |
| `useInstitutionalFlow(symbol?,days?,opts?)` | `GET /api/v1/market/institutional-flow` | `['market', 'institutional-flow', symbol, days]` | 300s | — | Recommendations(`symbol,30`), Market(`undefined,flowDays,enabled:activeTab==='flow'`), Intelligence(InstitutionalFlowChart) |
| `useSentimentSummary(symbol,days?,opts?)` | `GET /api/v1/market/sentiment/summary/{symbol}?days=...` | `['sentiment', 'summary', symbol, days]` | 60s | `!!symbol` | Recommendations(`symbol,7`) |
| `useSentimentTimeseries(symbol,days?,interval?,opts?)` | `GET /api/v1/market/sentiment/timeseries/{symbol}` | `['sentiment', 'timeseries', symbol, days, interval]` | 300s | `!!symbol` | Intelligence(SentimentTrendChart) |
| `useYieldCurve(opts?)` | `GET /api/v1/market/yield-curve` | `['market', 'yield-curve']` | 300s | — | Market(`enabled:activeTab==='macro'`) |
| `useHistoricalSpread(days?,opts?)` | `GET /api/v1/market/yield-curve/historical-spread?days=...` | `['market', 'yield-spread', days]` | 300s | — | Market(`30,enabled:activeTab==='macro'`) |
| `useMarketHeatmap(opts?)` | `GET /api/v1/market/heatmap` | `['market', 'heatmap']` | 60s | — | Market(`enabled:activeTab==='heatmap'`) |

#### Mutations

| Hook | API | 사용 |
|------|-----|------|
| `useAnalyzeCointegration(params)` | `POST /api/v1/market/cointegration` | Market |
| `useCompareVolatility(symbols,days)` | `POST /api/v1/market/volatility/compare` | Market |

### 11.4 Intelligence & AI API (`use-intelligence-queries.ts` — 14 queries + 2 mutations)

| Hook | Endpoint | queryKey | staleTime | enabled | 사용 |
|------|----------|----------|-----------|---------|------|
| `useLatestNews(page,pageSize,hours,opts?)` | `GET /api/v1/ai/news/latest?page=...&limit=...&hours=...` | `['news', 'latest', page, hours]` | 30s | — | Terminal(`1,24,20,refetchInterval:60s`), Dashboard(`1,48,5,staleTime:120s`) |
| `useTrendingNews(hours,opts?)` | `GET /api/v1/ai/news/trending?limit=20&hours=...` | `['news', 'trending', hours]` | 30s | — | Intelligence |
| `useESNewsSearch(query,searchOpts?,opts?)` | `GET /api/v1/search/news?q=...` | `['es-news-search', query, searchOptions]` | 60s | `query.length > 0` | Intelligence(뉴스 검색) |
| `useNewsSuggest(query,opts?)` | `GET /api/v1/search/news/suggest?q=...` | `['news-suggest', query]` | 30s | `query.length > 0` | Intelligence(`enabled:debouncedQuery.length>=2 && activeTab==='news'`) |
| `useAIBriefing(targetDate?,opts?)` | `GET /api/v1/ai/briefing?target_date=...` | `['ai', 'briefing', targetDate]` | 300s | — | Intelligence(BriefingTab) |
| `useAIOpportunities(opts?)` | `GET /api/v1/ai/opportunities` | `['ai', 'opportunities']` | 300s | — | Intelligence(OpportunitiesTab), Strategy(AIStrategyInsights) |
| `useCrawlerRecommendations(limit?,opts?)` | `GET /api/v1/ai/crawler-recommendations?limit=...` | `['crawler', 'recommendations', limit]` | 300s | — | Recommendations |
| `useAIInsights(request,opts?)` | `POST /api/v1/ai/insights` | `['ai', 'insights', request]` | 300s | — | Intelligence |
| `useSentimentRecent(symbol,limit?,opts?)` | `GET /api/v1/market/sentiment/recent/{symbol}?limit=...` | `['ai', 'sentiment-recent', symbol, limit]` | 60s | `!!symbol` | Recommendations(`symbol,15`) |
| `useSentimentHistory(params,opts?)` | `GET /api/v1/ai/sentiment/history` | `['ai', 'sentiment-history', params]` | 300s | — | Intelligence |
| `useAIRecommendations(request,opts?)` | `POST /api/v1/ai/recommend` | `['ai', 'recommendations', request]` | 300s | — | Intelligence |
| `useAITrendingTopics(params?,opts?)` | `GET /api/v1/ai/news/trending` | `['ai', 'trending-topics', params]` | 300s | — | Intelligence |
| `useAILatestNews(params?,opts?)` | `GET /api/v1/ai/news/latest` | `['ai', 'latest-news', params]` | 60s | — | Intelligence(`{limit:5,hours:6},staleTime:120s`), Dashboard(이벤트 배지) |
| `useNewsSentiment(params,opts?)` | `POST /api/v1/ai/news/sentiment` | `['ai', 'news-sentiment', params]` | 300s | — | Intelligence |

#### Mutations

| Hook | API | 사용 |
|------|-----|------|
| `useAnalyzeStock(symbol)` | `GET /api/v1/ai/analyze/{symbol}` | Recommendations (AI 분석 버튼) |
| `useExtractEntities(text)` | `POST /api/v1/ai/extract-entities` | Intelligence |

### 11.5 Strategy & Bot API (`use-strategy-queries.ts` — 13 queries + 13 mutations)

#### Queries

| Hook | Endpoint | queryKey | staleTime | refetchInterval | enabled | 사용 |
|------|----------|----------|-----------|----------------|---------|------|
| `useStrategies(opts?)` | `GET /api/v1/strategies` | `['strategies']` | 60s | — | — | Dashboard, Strategy(전략카드그리드) |
| `useStrategyPerformance(id,opts?)` | `GET /api/v1/strategies/{id}/performance` | `['strategies', id, 'performance']` | 60s | — | `!!id` | Strategy(상세패널) |
| `useStrategiesPerformance(ids,opts?)` | 병렬 `Promise.allSettled` | `['strategies-performance', ids]` | 60s | — | `ids.length>0` | Strategy(비교/그리드) |
| `useBacktestHistory(limit?,opts?)` | `GET /api/v1/strategies/backtest/results?limit=...` | `['backtest-history', limit]` | 30s | — | — | Strategy(bt-history 서브탭) |
| `useBotStatus(opts?)` | `GET /api/v1/bot/status` | `['bot', 'status']` | 5s | **10s** | — | Dashboard(`refetchInterval:30s,enabled:botState!=='disconnected'`), Strategy(BotStatusMonitor) |
| `useBotMode(opts?)` | `GET /api/v1/bot/mode` | `['bot', 'mode']` | 10s | — | — | Strategy |
| `useBotDirectStatus(opts?)` | `GET /api/v1/bot/control/status` | `['bot', 'direct-status']` | 5s | — | — | Strategy(bot 탭) |
| `useBotPositions(opts?)` | `GET /api/v1/bot/positions` | `['bot', 'positions']` | 10s | **30s** | — | Strategy(bot 탭) |
| `useBotJournal(params?,opts?)` | `GET /api/v1/bot/journal` | `['bot', 'journal', limit, offset]` | 10s | — | — | Strategy(bot 탭) |
| `useBotSentiment(opts?)` | `GET /api/v1/bot/sentiment` | `['bot', 'sentiment']` | 30s | **30s** | — | Strategy(AIStrategyInsights) |
| `useBotRiskStatus(opts?)` | `GET /api/v1/bot/risk/status` | `['bot', 'risk-status']` | 10s | **10s** | — | Strategy(bot 탭 리스크 패널) |
| `useBotAlgorithms(opts?)` | `GET /api/v1/bot/execution/algorithms` | `['bot', 'algorithms']` | 60s | — | — | Strategy(AlgoExecutionPanel) |
| `useRecentLogs(params?,opts?)` | `GET /api/v1/system/logs/recent` | `['logs', 'recent', level, limit, search]` | 5s | **5s** | — | Strategy(`{limit:50,search?},refetchInterval:5s when active`) |

#### Mutations

| Hook | API | invalidation onSuccess |
|------|-----|----------------------|
| `useCreateStrategy(params)` | `POST /api/v1/strategies` | `strategies()` |
| `useUpdateStrategy({id,data})` | `PUT /api/v1/strategies/{id}` | `strategy(id)`, `strategies()` |
| `useDeleteStrategy(id)` | `DELETE /api/v1/strategies/{id}` | `strategies()` |
| `useRunBacktest(request)` | `POST /api/v1/strategies/{id}/backtest` | (없음) |
| `useOptimizeStrategy(params)` | `POST /api/v1/strategies/optimize` | (없음) |
| `useStartStrategy(id)` | `POST /api/v1/strategies/{id}/start` | `strategy(id)`, `strategies()` |
| `useStopStrategy(id)` | `POST /api/v1/strategies/{id}/stop` | `strategy(id)`, `strategies()` |
| `usePauseStrategy(id)` | `POST /api/v1/strategies/{id}/pause` | `strategy(id)`, `strategies()` |
| `useStartBot()` | `POST /api/v1/bot/start` | `botStatus()` |
| `useStopBot()` | `POST /api/v1/bot/stop` | `botStatus()` |
| `useSetBotMode(mode)` | `PUT /api/v1/bot/mode` | `botMode()`, `botStatus()` |
| `useSimulateExecution(params)` | `POST /api/v1/bot/execution/simulate` | (없음) |
| `useCalculatePositionSize(params)` | `POST /api/v1/bot/position-sizing/calculate` | (없음) |

### 11.6 Portfolio & Reporting API (`use-portfolio-queries.ts` — 8 queries)

| Hook | Endpoint | queryKey | staleTime | refetchInterval | enabled | 사용 |
|------|----------|----------|-----------|----------------|---------|------|
| `usePortfolioSummary(opts?)` | `GET /api/v1/portfolio` | `['portfolio']` | 30s | **60s** (bg=false) | — | Portfolio(holdings 탭) |
| `usePortfolioRisk(lookback?,opts?)` | `GET /api/v1/portfolio/risk?lookback_days=...` | `['portfolio', 'risk', days]` | 60s | — | — | Portfolio(risk 서브탭, `lookback=30`) |
| `useTradeMarkers(symbol,params?,opts?)` | `GET /api/v1/portfolio/trades/markers` | `['portfolio', 'trade-markers', symbol]` | 60s | — | `!!symbol` | Terminal(SmartChart 차트 마커) |
| `useEquityCurve(days?,opts?)` | `GET /api/v1/reports/equity-curve?days=...` | `['reports', 'equity-curve', days]` | 60s | — | — | Dashboard(`30,staleTime:300s`), Portfolio(`equityPeriod,enabled:equitySource==='balance'`) |
| `usePnLReport(params,opts?)` | `GET /api/v1/reports/pnl?start_date=...&end_date=...` | `['reports', 'pnl', start, end]` | 60s | — | — | Portfolio(`enabled:equitySource==='pnl'`), Reports |
| `useFeeReport(params,opts?)` | `GET /api/v1/reports/fees?start_date=...&end_date=...` | `['reports', 'fees', start, end]` | 60s | — | — | Reports(FeeAnalysis) |
| `useBalanceHistory(params,opts?)` | `GET /api/v1/reports/balance-history?days=...` | `['reports', 'balance-history', days]` | 60s | — | — | Portfolio |
| `usePnLCalendar(year,opts?)` | `GET /api/v1/reports/pnl?start=year-01-01&end=year-12-31` | `['reports', 'pnl', startDate, endDate]` | 300s | — | — | Reports(PnLCalendar) |

### 11.7 Social API (`use-social-queries.ts` — 8 queries + 16 mutations)

#### Queries

| Hook | queryKey | staleTime | refetchInterval | 사용 |
|------|----------|-----------|----------------|------|
| `useWatchlist(opts?)` | `['watchlist']` | 30s | — | Terminal, Intelligence(`staleTime:60s`) |
| `useWatchlistGroups(opts?)` | `['watchlist-groups']` | 30s | — | Terminal(관심종목 그룹) |
| `useAlertSummary(opts?)` | `['alerts', 'summary']` | 15s | **30s** | Topbar(알림 배지) |
| `useAlerts(filter?,opts?)` | `['alerts', 'list', filter]` | 10s | **15s** | Settings(알림 탭) |
| `useNoteSummary(opts?)` | `['notes', 'summary']` | 30s | — | Strategy(tools) |
| `useNotes(search?,noteType?,opts?)` | `['notes', 'list', search, noteType]` | 10s | — | Strategy(tools > notes) |
| `useUserProfile(opts?)` | `['user', 'profile']` | 60s | — | Settings(profile) |
| `useUserPreferences(opts?)` | `['user', 'preferences']` | 60s | — | Settings(preferences) |

#### Mutations (16개)

| Hook | invalidation |
|------|-------------|
| `useAddToWatchlist(symbol)` | `['watchlist']` |
| `useRemoveFromWatchlist(symbol)` | `['watchlist']` |
| `useCreateWatchlistGroup(data)` | `['watchlist-groups']` |
| `useDeleteWatchlistGroup(id)` | `['watchlist-groups']` |
| `useAddToWatchlistGroup(listId,symbol)` | `['watchlist-groups']` |
| `useRemoveFromWatchlistGroup(listId,symbol)` | `['watchlist-groups']` |
| `useCreateAlert(data)` | `['alerts']` |
| `useUpdateAlert(id,data)` | `['alerts']`, `alert(id)` |
| `useDeleteAlert(id)` | `['alerts']` |
| `useCreateNote(data)` | `['notes']` |
| `useTogglePinNote(noteId)` | `['notes']` |
| `useDeleteNote(noteId)` | `['notes']` |
| `useUpdateNote(noteId,data)` | `['notes']` |
| `useArchiveNote(noteId)` | `['notes']` |
| `useUpdateProfile(data)` | `userProfile()` |
| `useUpdatePreferences(data)` | `userPreferences()` |

### 11.8 System & Admin API (`use-system-queries.ts` — 20 queries + 14 mutations)

#### Queries

| Hook | Endpoint | queryKey | staleTime | refetchInterval | 사용 |
|------|----------|----------|-----------|----------------|------|
| `useDetailedHealth(opts?)` | `GET /api/v1/system/health/detailed` | `detailedHealth()` | 15s | **30s** | Admin(SystemHealthDashboard) |
| `useAdminHealth(opts?)` | `GET /api/v1/admin/health` | `['admin', 'health']` | 15s | **30s** | Admin |
| `useMetricsSummary(opts?)` | `GET /api/v1/system/metrics/summary` | `metricsSummary()` | 15s | **30s** | Admin |
| `useSystemConnections(opts?)` | `GET /api/v1/system/connections` | `systemConnections()` | 10s | **30s** | Admin |
| `useSystemAlerts(level?,opts?)` | `GET /api/v1/system/alerts` | `systemAlerts(level)` | 15s | **30s** | Admin |
| `useSystemVersion(opts?)` | `GET /api/v1/system/version` | `['system', 'version']` | 300s | — | Admin |
| `useCurrentUser(opts?)` | `GET /api/v1/auth/me` | `['auth', 'me']` | 60s | — | AppLayout(인증 hydration) |
| `useNotificationSettings(opts?)` | `GET /api/v1/system/notification-settings` | `notificationSettings()` | 60s | — | Settings |
| `useCrawlerLogs(limit?,opts?)` | `GET /api/v1/system/logs/recent?limit=...` | `crawlerLogs(limit)` | 10s | **30s** | Admin |
| `useDLQTasks(opts?)` | `GET /api/v1/admin/dlq/tasks?limit=100` | `dlqTasks()` | 10s | **15s** | Admin(AdminDLQTab) |
| `useAdminSystemInfo(opts?)` | `GET /api/v1/admin/system/info` | `['admin', 'system']` | 30s | — | Admin |
| `useAdminUsers(search?,opts?)` | `GET /api/v1/admin/users` | `['admin', 'users', search]` | 30s | — | Admin(AdminUsersTab) |
| `useCircuitBreakerStatus(opts?)` | `GET /api/v1/circuit-breaker/status` | `circuitBreakerStatus()` | 10s | **15s** | Admin(CircuitBreakerPanel) |
| `useCircuitBreakerHealth(opts?)` | `GET /api/v1/circuit-breaker/health-check` | `circuitBreakerHealth()` | 10s | **15s** | Admin |
| `useCircuitBreakerEvents(limit?,opts?)` | `GET /api/v1/circuit-breaker/events` | `circuitBreakerEvents(limit)` | 10s | — | Admin |
| `useTradingLockStatus(opts?)` | `GET /api/v1/circuit-breaker/trading-lock` | `tradingLockStatus()` | 5s | **10s** | Admin |
| `useCrawlerScheduler(opts?)` | `GET {CRAWLER_URL}/scheduler/status` | `['crawler', 'scheduler']` | 30s | — | Admin(CrawlerStatus) |
| `usePipelineRuns(opts?)` | `GET {CRAWLER_URL}/pipeline/runs` | `['crawler', 'pipeline-runs']` | 30s | — | Admin |
| `useCrawlerNewsHealth(opts?)` | `GET {CRAWLER_URL}/api/news/health` | `['crawler', 'news-health']` | 30s | — | Admin |
| `useDashboardSummary(opts?)` | `GET /api/v1/dashboard/summary` | `['dashboard', 'summary', accountNumber]` | 15s | **30s** | Dashboard(BFF) |

#### Mutations (14개)

| Hook | API | invalidation |
|------|-----|-------------|
| `useSendTelegramTest(msg)` | `POST /api/v1/system/telegram-test` | (없음) |
| `useReplayDLQ(ids)` | `POST /api/v1/admin/dlq/replay` | `dlqTasks()` |
| `useUpdateConfig(cfg)` | `POST /api/v1/admin/config/update` | (없음) |
| `useFlushCache()` | `POST /api/v1/admin/cache/flush` | (없음) |
| `useMaintenanceMode()` | `POST /api/v1/admin/config/update` | (없음) |
| `useTriggerESSync()` | `POST /api/v1/admin/es-sync` | (없음) |
| `useUpdateUserRole(userId,data)` | `PUT /api/v1/admin/users/{id}/role` | `['admin', 'users']` |
| `useResetCircuitBreaker(name)` | `POST /api/v1/circuit-breaker/reset/{name}` | `['circuit-breaker']` |
| `useResetAllCircuitBreakers()` | `POST /api/v1/circuit-breaker/reset-all` | `['circuit-breaker']` |
| `useSetTradingLock(params)` | `POST /api/v1/circuit-breaker/trading-lock` | `tradingLockStatus()` |
| `useForceOpenCircuitBreaker(name)` | `POST /api/v1/circuit-breaker/{name}/force-open` | `circuitBreakerStatus()` |
| `useTriggerCrawlerTask(id)` | `POST {CRAWLER}/scheduler/tasks/{id}/trigger` | `['crawler']` |
| `useRunRecommendationPipeline()` | `POST {CRAWLER}/pipeline/recommendations/run` | `['crawler']` |
| `useTriggerNewsCrawl()` | `POST {CRAWLER}/api/news/trigger` | `['crawler']` |

### 11.9 Prediction API (`use-prediction-queries.ts` — 4 queries + 1 mutation)

| Hook | Endpoint | queryKey | staleTime | enabled | 사용 |
|------|----------|----------|-----------|---------|------|
| `usePredictionScore(symbol,opts?)` | `GET /api/v1/prediction/score/{symbol}` | `['prediction', 'score', symbol]` | **300s** | `!!symbol` | Prediction(ScoreGauge), Intelligence(SignalRadarChart) |
| `usePredictionBatchScores(symbols,topN?,opts?)` | `POST /api/v1/prediction/score/batch` | `['prediction', 'batch', ...symbols]` | 300s | `symbols.length>0` | Intelligence(`watchlistSymbols,30,enabled:watchlistSymbols.length>0,staleTime:300s`), WatchlistAISummary, StockComparisonView |
| `usePredictionForecast(symbol,days?,opts?)` | `GET /api/v1/prediction/forecast/{symbol}?days=...` | `['prediction', 'forecast', symbol, days]` | **600s** | `!!symbol` | Prediction(ForecastChart), Intelligence(ForecastChart) |
| `usePredictionAnomalies(symbol,opts?)` | `GET /api/v1/prediction/anomalies/{symbol}` | `['prediction', 'anomalies', symbol]` | 300s | `!!symbol` | Prediction(AnomalyAlertPanel), Intelligence(AnomalyAlertPanel) |

#### Mutation
| `usePredictionBatchScoresMutation()` | `POST /api/v1/prediction/score/batch` | — | Prediction("Top 10 스캔" 버튼) |

### 11.10 Unified Hooks (composite — `use-unified-positions.ts`, `use-unified-query.ts`)

#### `useUnifiedPositions()` (NOT a React Query hook)
| 항목 | 값 |
|------|-----|
| **내부 쿼리** | `useKisBalance({staleTime:10s})` + `useKisAccountSummary({staleTime:10s})` + `usePositions({staleTime:10s})` |
| **우선순위** | KIS Balance (실시간 브로커) → DB Positions (fallback) |
| **Returns** | `UnifiedPositionResult: { summary, accountSummary, source: 'kis'|'db'|'none', isLoading, isError, refetch }` |
| **Transform** | `kisRecordToPosition()`: raw KIS `Record<string,string>` → `PortfolioPosition` |
| **Memoized** | `useMemo` on all query data and states |
| **사용** | Dashboard(StatCards, PortfolioHeatmap, OnboardingGuide), Terminal(positions), Recommendations, Portfolio |

#### `useUnifiedQuery<T>(kisQuery, lsQuery, opts?)`
| 항목 | 값 |
|------|-----|
| **Behavior** | KIS-first with LS fallback (invertible via `preferLs: true`) |
| **Returns** | `{ data, isLoading, isError, source: 'kis'|'ls'|null, refetch }` |
| **Empty check** | `null`, `undefined`, empty array, empty object all treated as empty |
| **Utility** | `getSourceLabel(source)`: `'kis'→'KIS'`, `'ls'→'LS'`, `null→''` |

---

## 12. KIS API 상세 활용 매핑

> `use-kis-queries.ts` — 프론트엔드에서 사용하는 모든 KIS OpenAPI Hook 명세  
> **~131 Queries + 6 Mutations = ~137 Hooks** (자체 `kisQueryKeys` 레지스트리 사용)

### 12.1 국내주식 시세 (`kisDomesticApi` — 13 queries)

| # | Hook | Endpoint | kisQueryKey | staleTime | enabled | 사용 위치 (페이지별 호출 파라미터) |
|---|------|----------|-------------|-----------|---------|-------------------------------|
| 1 | `useKisQuote(symbol,opts?)` | `GET /api/v1/kis/quote/{symbol}` | `kisQueryKeys.quote(symbol)` | **5s** | `!!symbol` | Terminal(`staleTime:10s,refetchInterval:15s`), Dashboard, Recommendations |
| 2 | `useKisQuoteV2(symbol,opts?)` | `GET /api/v1/kis/quote-v2/{symbol}` | `kisQueryKeys.quoteV2(symbol)` | **5s** | `!!symbol` | Terminal(`staleTime:10s`) |
| 3 | `useKisAsking(symbol,opts?)` | `GET /api/v1/kis/asking-price/{symbol}` | `kisQueryKeys.asking(symbol)` | **3s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`) |
| 4 | `useKisDaily(symbol,opts?)` | `GET /api/v1/kis/daily-price/{symbol}` | `kisQueryKeys.daily(symbol)` | **30s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`) |
| 5 | `useKisTimeChart(symbol,opts?)` | `GET /api/v1/kis/time-chart/{symbol}` | `kisQueryKeys.timeChart(symbol)` | **10s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`) |
| 6 | `useKisDailyChart(symbol,opts?)` | `GET /api/v1/kis/daily-chart/{symbol}` | `kisQueryKeys.dailyChart(symbol)` | **60s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`) |
| 7 | `useKisVolumePower(symbol,opts?)` | `GET /api/v1/kis/volume-power/{symbol}` | `kisQueryKeys.volumePower(symbol)` | **5s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`), Strategy |
| 8 | `useKisConclusionTime(symbol,opts?)` | `GET /api/v1/kis/conclusion-time/{symbol}` | `kisQueryKeys.conclusionTime(symbol)` | **3s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`) |
| 9 | `useKisQuoteBalance(symbol,opts?)` | `GET /api/v1/kis/quote-balance/{symbol}` | `kisQueryKeys.quoteBalance(symbol)` | **5s** | `!!symbol` | Terminal(`enabled:bottomTab==='fundamentals'`) |
| 10 | `useKisViStatus(symbol,opts?)` | `GET /api/v1/kis/vi-status/{symbol}` | `kisQueryKeys.viStatus(symbol)` | default | `!!symbol` | Terminal(VI발동표시) |
| 11 | `useKisOvertimePrice(symbol,opts?)` | `GET /api/v1/kis/overtime-price/{symbol}` | `kisQueryKeys.overtimePrice(symbol)` | **5s** | `!!symbol` | Terminal(`enabled:bottomTab==='kis-investor'`) |
| 12 | `useKisInvestOpbysec(symbol,opts?)` | `GET /api/v1/kis/invest-opbysec/{symbol}` | inline | default | `!!symbol` | RecommendationsSupplementary |
| 13 | `useKisHtsTopView(opts?)` | `GET /api/v1/kis/hts-top-view` | inline | default | — | Market 보조분석 |

### 12.2 투자자/수급 (10 queries)

| # | Hook | Endpoint | kisQueryKey | staleTime | enabled | 사용 |
|---|------|----------|-------------|-----------|---------|------|
| 1 | `useKisInvestor(symbol,opts?)` | `GET /api/v1/kis/investor/{symbol}` | `kisQueryKeys.investor(symbol)` | **10s** | `!!symbol` | Terminal(`enabled:bottomTab==='kis-investor'`) |
| 2 | `useKisMember(symbol,opts?)` | `GET /api/v1/kis/member/{symbol}` | `kisQueryKeys.member(symbol)` | **10s** | `!!symbol` | Terminal(`enabled:bottomTab==='kis-investor'`) |
| 3 | `useKisInvestorByStock(symbol,opts?)` | `GET /api/v1/kis/investor/by-stock-daily/{symbol}` | `kisQueryKeys.investorByStock(symbol)` | **30s** | `!!symbol` | Terminal 보조분석 |
| 4 | `useKisInvestorDailyMarket(opts?)` | `GET /api/v1/kis/investor/daily-by-market` | `kisQueryKeys.investorDaily()` | **30s** | — | Market(`enabled:kisRankSub==='investor'`) |
| 5 | `useKisInvestorTrendEstimate(symbol,opts?)` | `GET /api/v1/kis/investor/trend-estimate/{symbol}` | inline | default | `!!symbol` | Recommendations |
| 6 | `useKisProgramByStock(symbol,opts?)` | `GET /api/v1/kis/program/by-stock/{symbol}` | `kisQueryKeys.programByStock(symbol)` | **30s** | `!!symbol` | Terminal(`enabled:bottomTab==='kis-investor'`) |
| 7 | `useKisProgramToday(opts?)` | `GET /api/v1/kis/program/today` | `kisQueryKeys.programToday()` | **30s** | — | Market(`enabled:kisRankSub==='program'`), Strategy |
| 8 | `useKisCompProgramDaily(opts?)` | `GET /api/v1/kis/program/daily` | `['kis', 'program', 'comp-daily']` | default | — | MarketSupplementary |
| 9 | `useKisInvestorProgramToday(opts?)` | `GET /api/v1/kis/program/investor-today` | `['kis', 'program', 'investor-today']` | default | — | Market |
| 10 | `useKisProgramByStockDaily(symbol,opts?)` | `GET /api/v1/kis/program/by-stock-daily/{symbol}` | `['kis', 'program', 'by-stock-daily', symbol]` | default | `!!symbol` | Terminal 보조 |

### 12.3 외국인/기관 (3 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisFrgnmemPchsTrend(symbol,opts?)` | `GET /api/v1/kis/foreign/pchs-trend` | default | Recommendations |
| 2 | `useKisFrgnmemTradeEstimate(opts?)` | `GET /api/v1/kis/foreign/trade-estimate` | default | Market |
| 3 | `useKisFrgnmemTradeTrend(symbol,opts?)` | `GET /api/v1/kis/foreign/trade-trend` | default | Recommendations |

### 12.4 순위/랭킹 (16 queries)

| # | Hook | Endpoint | staleTime | Market 서브탭 (enabled 조건) |
|---|------|----------|-----------|---------------------------|
| 1 | `useKisFluctuationDetail(opts?)` | `GET /api/v1/kis/ranking/fluctuation-detail` | **10s** | `kisRankSub==='fluctuation'` |
| 2 | `useKisVolumeSurge(opts?)` | `GET /api/v1/kis/ranking/volume-surge` | **10s** | `kisRankSub==='volume'` (+Strategy) |
| 3 | `useKisNewHighlow(opts?)` | `GET /api/v1/kis/ranking/new-highlow` | **30s** | `kisRankSub==='highlow'` |
| 4 | `useKisQuickChange(opts?)` | `GET /api/v1/kis/ranking/quick-change` | **10s** | `kisRankSub==='quick'` |
| 5 | `useKisTopInterest(opts?)` | `GET /api/v1/kis/ranking/top-interest` | **30s** | `kisRankSub==='interest'` |
| 6 | `useKisTradeGrowth(opts?)` | `GET /api/v1/kis/ranking/trade-growth` | **30s** | `kisRankSub==='growth'` |
| 7 | `useKisBulkTrans(opts?)` | `GET /api/v1/kis/ranking/bulk-trans` | **30s** | `kisRankSub==='bulk'` |
| 8 | `useKisCaptureUplow(opts?)` | `GET /api/v1/kis/ranking/capture-uplow` | **30s** | `kisRankSub==='capture'` |
| 9 | `useKisUpdownRate(opts?)` | `GET /api/v1/kis/ranking/updown-rate` | **30s** | `kisRankSub==='updown'` |
| 10 | `useKisTradeTurnover(opts?)` | `GET .../trade-turnover` | default | MarketSupplementary |
| 11 | `useKisTradeVolume(opts?)` | `GET .../trade-volume` | default | MarketSupplementary |
| 12 | `useKisTradeByAmount(opts?)` | `GET .../trade-by-amount` | default | MarketSupplementary |
| 13 | `useKisTradedByCompany(opts?)` | `GET .../traded-by-company` | **30s** | MarketSupplementary |
| 14 | `useKisTradePbmn(opts?)` | `GET .../trade-pbmn` | default | MarketSupplementary |
| 15 | `useKisPbarTratio(opts?)` | `GET .../pbar-tratio` | default | MarketSupplementary |
| 16 | `useKisPreferDisparity(opts?)` | `GET .../prefer-disparity` | default | MarketSupplementary |

> **주의**: Market 페이지에서 KIS 순위 hooks는 모두 `enabled: activeTab === 'kis-ranking' && kisRankSub === '...'` 조건이 걸려 해당 서브탭이 활성화될 때만 fetch

### 12.5 시간외/예상체결 (7 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisOvertimeFluctuation(opts?)` | `GET /api/v1/kis/overtime-fluctuation` | **10s** | Market(`enabled:kisRankSub==='overtime-fluct'`) |
| 2 | `useKisOvertimeVolume(opts?)` | `GET /api/v1/kis/overtime-volume` | **10s** | Market(`enabled:kisRankSub==='overtime-vol'`) |
| 3 | `useKisExpClosing(symbol,opts?)` | `GET /api/v1/kis/expected/closing/{symbol}` | **5s** | Recommendations |
| 4 | `useKisExpPriceTrend(opts?)` | `GET /api/v1/kis/expected/price-trend` | **10s** | Market 보조분석 |
| 5 | `useKisExpTransUpdown(opts?)` | `GET /api/v1/kis/expected/trans-updown` | default | Market 보조분석 |
| 6 | `useKisExpIndexTrend(opts?)` | `GET /api/v1/kis/expected/index-trend` | default | Market 보조분석 |
| 7 | `useKisExpTotalIndex(opts?)` | `GET /api/v1/kis/expected/total-index` | default | Market 보조분석 |

### 12.6 재무/배당 (2 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisFinanceRatio(symbol,opts?)` | `GET /api/v1/kis/financial/{symbol}/ratio-all` | **300s** | Recommendations, Strategy(new) |
| 2 | `useKisDividendRate(symbol,opts?)` | `GET /api/v1/kis/financial/{symbol}/dividend-rate` | **300s** | Portfolio(DividendTab) |

### 12.7 신용/대차 (4 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisDailyCreditBalance(symbol,opts?)` | `GET /api/v1/kis/credit/daily/{symbol}` | **60s** | Terminal(`enabled:bottomTab==='kis-investor'`), Market |
| 2 | `useKisCreditByCompany(symbol,opts?)` | `GET .../credit/by-company/{symbol}` | default | PortfolioSupplementary |
| 3 | `useKisDailyLoanTrans(symbol,opts?)` | `GET .../credit/daily-loan/{symbol}` | default | PortfolioSupplementary |
| 4 | `useKisLendableByCompany(symbol,opts?)` | `GET .../lendable/{symbol}` | default | PortfolioSupplementary |

### 12.8 KSD 기업공시 (4 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisKsdDividend(symbol,opts?)` | `GET /api/v1/kis/corporate/{symbol}/dividend-detail` | **300s** | DividendTab, Recommendations |
| 2 | `useKisKsdListInfo(symbol,opts?)` | `GET .../list-info` | default | PortfolioSupplementary |
| 3 | `useKisKsdMandDeposit(symbol,opts?)` | `GET .../mand-deposit` | default | PortfolioSupplementary |
| 4 | `useKisKsdPubOffer(symbol,opts?)` | `GET .../pub-offer` | default | PortfolioSupplementary |

### 12.9 지수/시장정보 (5 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisIndexCategory(code?,opts?)` | `GET /api/v1/kis/index/{code}/category` | **60s** | Strategy (code='0001') |
| 2 | `useKisMarketTime(opts?)` | `GET /api/v1/kis/market/time` | **60s** | Dashboard, Admin |
| 3 | `useKisHoliday(opts?)` | `GET /api/v1/kis/market/holiday` | **86,400s** (24h) | Admin |
| 4 | `useKisMarketValue(symbol,opts?)` | `GET .../financial/{symbol}/market-value` | default | Recommendations |
| 5 | `useKisDailyTradeVolume(symbol,opts?)` | `GET .../daily-trade-volume/{symbol}` | default | Terminal 보조 |

### 12.10 조건검색/관심종목 (5 queries)

| # | Hook | Endpoint | staleTime | enabled | 사용 |
|---|------|----------|-----------|---------|------|
| 1 | `useKisPsearchTitle(opts?)` | `GET /api/v1/kis/psearch/titles` | **60s** | — | Strategy(new) |
| 2 | `useKisPsearchResult(seqNo,opts?)` | `GET /api/v1/kis/psearch/result?seq_no=...` | **10s** | `!!seqNo` | Strategy(new) |
| 3 | `useKisInterestGroups(opts?)` | `GET /api/v1/kis/watchlist/groups` | **60s** | — | Terminal(`staleTime:60s`) |
| 4 | `useKisInterestStocks(group,opts?)` | `GET .../groups/{group}/stocks` | **30s** | `!!group` | Terminal(`enabled:!!kisGroupId`) |
| 5 | `useKisMultiPrice(symbols,opts?)` | `GET .../multi-price?symbols=...` | default | — | Terminal |

### 12.11 계좌 (11 queries)

| # | Hook | Endpoint | kisQueryKey | staleTime | 사용 |
|---|------|----------|-------------|-----------|------|
| 1 | `useKisBalance(opts?)` | `GET /api/v1/kis/account/balance` | `kisBalance()` | **10s** | Dashboard(`staleTime:120s`), Portfolio(KisBalanceTab), **UnifiedPositions** |
| 2 | `useKisAccountFull(opts?)` | `GET /api/v1/kis/account/balance-full` | `kisAccountFull()` | **10s** | Dashboard(`staleTime:120s`) |
| 3 | `useKisAccountSummary(opts?)` | `GET /api/v1/kis/account/summary` | `kisAccountSummary()` | **10s** | **UnifiedPositions** (내부 쿼리) |
| 4 | `useKisCcnl(opts?)` | `GET /api/v1/kis/account/ccnl` | `kisCcnl()` | **5s** | Dashboard(`staleTime:60s`), Portfolio(KisBalanceTab) |
| 5 | `useKisDailyCcld(opts?)` | `GET /api/v1/kis/account/daily-ccld` | `kisDailyCcld()` | **30s** | Portfolio(KisBalanceTab) |
| 6 | `useKisBalanceRlzPl(opts?)` | `GET .../realized-pl` | `kisBalanceRlzPl()` | default | PortfolioSupplementary |
| 7 | `useKisCreditPsamount(opts?)` | `GET .../credit-amount` | `kisCreditPsamount()` | default | PortfolioSupplementary |
| 8 | `useKisAfterHourBalance(opts?)` | `GET .../after-hour-balance` | `kisAfterHourBalance()` | default | PortfolioSupplementary |
| 9 | `useKisPeriodTradeProfit(opts?)` | `GET .../period-trade-profit` | `kisPeriodTradeProfit()` | default | PortfolioSupplementary |
| 10 | `useKisSellAvailable(opts?)` | `GET .../cancel-available` | inline | default | PortfolioSupplementary |
| 11 | `useKisProfitAssetIndex(opts?)` | `GET .../ranking/profit-asset-index` | inline | default | PortfolioSupplementary |

### 12.12 채권 (`kisBondApi` — 5 queries + 2 mutations)

#### Queries

| # | Hook | Endpoint | staleTime | 사용 컴포넌트 |
|---|------|----------|-----------|-------------|
| 1 | `useKisBondPrice(symbol,opts?)` | `GET /api/v1/kis/bond/{symbol}/price-full` | **10s** | BondsTradingPanel |
| 2 | `useKisBondBalance(opts?)` | `GET /api/v1/kis/bond/balance` | **30s** | BondsTradingPanel |
| 3 | `useKisBondAsking(symbol,opts?)` | `GET .../bond/{symbol}/asking` | **10s** | BondsTradingPanel |
| 4 | `useKisBondDailyChart(symbol,opts?)` | `GET .../bond/{symbol}/daily-chart` | **60s** | BondsTradingPanel |
| 5 | `useKisBondIssueInfo(symbol,opts?)` | `GET .../bond/{symbol}/issue-info` | **300s** | BondsTradingPanel |

#### Mutations
| `useKisBondBuy(body)` | `POST /api/v1/kis/bond/buy` | BondsTradingPanel |
| `useKisBondSell(body)` | `POST /api/v1/kis/bond/sell` | BondsTradingPanel |

### 12.13 선물/옵션 (`kisFuturesApi` — 14 queries + 1 mutation)

#### Queries

| # | Hook | Endpoint | staleTime | 사용 컴포넌트 |
|---|------|----------|-----------|-------------|
| 1 | `useKisFuturesPrice(symbol,opts?)` | `GET /api/v1/kis/futures/{symbol}/price` | **5s** | DerivativesTradingPanel |
| 2 | `useKisFuturesBalance(opts?)` | `GET .../futures/balance` | **10s** | DerivativesTradingPanel |
| 3 | `useKisFuturesAsking(symbol,opts?)` | `GET .../futures/{symbol}/asking` | default | DerivativesSupplementary |
| 4 | `useKisFuturesExpPrice(symbol,opts?)` | `GET .../futures/{symbol}/exp-price` | default | DerivativesSupplementary |
| 5 | `useKisFuturesDisplayBoardFutures(opts?)` | `GET .../futures/display/futures` | default | DerivativesTradingPanel |
| 6 | `useKisFuturesDisplayBoardOptions(opts?)` | `GET .../futures/display/options` | default | DerivativesSupplementary |
| 7 | `useKisFuturesSettlementPl(opts?)` | `GET .../futures/balance/settlement-pl` | default | PortfolioRiskEnhanced |
| 8 | `useKisFuturesValuationPl(opts?)` | `GET .../futures/balance/valuation-pl` | default | PortfolioRiskEnhanced |
| 9 | `useKisFuturesCcnl(opts?)` | `GET .../futures/ccnl` | default | DerivativesSupplementary |
| 10 | `useKisFuturesCcnlBstime(opts?)` | `GET .../futures/ccnl-bstime` | default | DerivativesSupplementary |
| 11 | `useKisFuturesDailyFee(opts?)` | `GET .../futures/daily-fee` | default | DerivativesSupplementary |
| 12 | `useKisFuturesDeposit(opts?)` | `GET .../futures/deposit` | default | PortfolioSupplementary |
| 13 | `useKisFuturesNgtBalance(opts?)` | `GET .../futures/ngt/balance` | default | DerivativesSupplementary |
| 14 | `useKisFuturesNgtCcnl(opts?)` | `GET .../futures/ngt/ccnl` | default | DerivativesSupplementary |

#### Mutation
| `useKisFuturesOrder(body)` | `POST /api/v1/kis/futures/order` | DerivativesTradingPanel |

### 12.14 해외주식/선물 (`kisOverseasApi` — 18+ queries + 1 mutation)

#### Queries

| # | Hook | Endpoint | staleTime | 사용 컴포넌트 |
|---|------|----------|-----------|-------------|
| 1 | `useKisOverseasPrice(exchange,symbol,opts?)` | `GET .../overseas/stock/{ex}/{sym}/price` | **5s** | OverseasTradingPanel |
| 2 | `useKisOverseasDaily(exchange,symbol,opts?)` | `GET .../daily` | **30s** | OverseasTradingPanel |
| 3 | `useKisOverseasBalance(opts?)` | `GET .../balance-full` | **10s** | OverseasTradingPanel |
| 4 | `useKisOverseasSearch(keyword,opts?)` | `GET .../search?keyword=...` | **60s** | OverseasTradingPanel (`enabled:keyword.length>=2`) |
| 5 | `useKisOverseasMarketTime(opts?)` | `GET .../overseas/market-time` | **3,600s** (1h) | OverseasTradingPanel |
| 6 | `useKisOverseasPriceDetail(ex,sym,opts?)` | `GET .../price-detail` | default | OverseasSupplementary |
| 7 | `useKisOverseasAsking(ex,sym,opts?)` | `GET .../asking` | default | OverseasSupplementary |
| 8 | `useKisOverseasCcnl(ex,sym,opts?)` | `GET .../ccnl` | default | OverseasSupplementary |
| 9 | `useKisOverseasDetailBalance(opts?)` | `GET .../present-balance` | default | OverseasSupplementary |
| 10 | `useKisOverseasOpenOrders(opts?)` | `GET .../open-orders` | default | OverseasSupplementary |
| 11 | `useKisOverseasDailyCcld(opts?)` | `GET .../daily-ccld` | default | OverseasSupplementary |
| 12 | `useKisOverseasUnsettled(opts?)` | `GET .../unsettled` | default | OverseasSupplementary |
| 13 | `useKisOverseasStockDetail(ex,sym,opts?)` | `GET .../stock-detail` | default | OverseasSupplementary |
| 14 | `useKisOverseasNews(ex,sym,opts?)` | `GET .../news` | default | OverseasSupplementary |
| 15 | `useKisOverseasMarketCap(ex,sym,opts?)` | `GET .../market-cap` | default | OverseasSupplementary |
| 16 | `useKisOverseasVolumePower(ex,sym,opts?)` | `GET .../volume` | default | OverseasSupplementary |
| 17 | `useKisOverseasReserveList(opts?)` | `GET .../reserve-list` | default | OverseasSupplementary |
| 18 | `useKisOverseasFuturesPrice(sym,opts?)` | `GET .../futureoption/{sym}/price` | default | OverseasFuturesSuppl. |
| 18+ | `useKisOverseasFuturesBalance/Ccnl/Deposit/Margin(opts?)` | 각 endpoint | default | OverseasFuturesSuppl. |

#### Mutation
| `useKisOverseasOrder({exchange,symbol,side,qty,price})` | `POST .../overseas/stock/order` | OverseasTradingPanel |

### 12.15 ELW (`kisElwApi` — 4+ queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisElwIndicatorRank(params,opts?)` | `GET /api/v1/kis/elw/indicator-rank` | **30s** | MarketSupplementary |
| 2 | `useKisElwVolumeRank(params,opts?)` | `GET .../volume-rank` | **30s** | EtfElwPanel |
| 3 | `useKisElwUdrlAssetList(opts?)` | `GET .../udrl-asset-list` | **60s** | EtfElwPanel |
| 4 | `useKisElwSensitivityRank(params,opts?)` | `GET .../sensitivity-rank` | default | MarketSupplementary |

> KIS ELW 추가 hooks (indicator-trend, sensitivity-trend, lp-trade-trend, volatility-trend, newly-listed, expiration-stocks, compare-stocks)는 ElwSupplementary / RecommendationsSupplementary에서 symbol과 함께 호출

### 12.16 ETF (`kisEtfApi` — 5 queries)

| # | Hook | Endpoint | staleTime | 사용 |
|---|------|----------|-----------|------|
| 1 | `useKisEtfPrice(symbol,opts?)` | `GET /api/v1/kis/etf/{symbol}` | **5s** | EtfElwPanel |
| 2 | `useKisEtfComponents(symbol,opts?)` | `GET .../components` | **60s** | EtfElwPanel |
| 3 | `useKisEtfNavDaily(symbol,start,end,opts?)` | `GET .../nav-daily` | **60s** | EtfSupplementary (`enabled:!!symbol && !!start && !!end`) |
| 4 | `useKisEtfNavTrend(symbol,opts?)` | `GET .../nav-trend` | **60s** | EtfElwPanel |
| 5 | `useKisEtfTimeChart(symbol,opts?)` | `GET .../nav-time` | default | EtfSupplementary |

### 12.17 KIS 주문 Mutations (2개)

| Hook | API | 사용 | invalidation |
|------|-----|------|-------------|
| `useKisOrderCash(body)` | `POST /api/v1/kis/order/cash` | Terminal (KIS 직접주문) | **없음** — caller가 수동 refresh |
| `useKisOrderCancel(body)` | `POST /api/v1/kis/order/cancel` | Terminal (KIS 주문취소) | **없음** — caller가 수동 refresh |

### 12.18 WebSocket Types

| Hook | Endpoint | staleTime | 사용 |
|------|----------|-----------|------|
| `useKisWsTypes(category?,opts?)` | WS types endpoint | **300s** | Market(WsTypesPanel) |

---

## 13. LS API 상세 활용 매핑

> `use-ls-queries.ts` — LS증권 OpenAPI Hook 명세  
> **~75 Queries** (자체 `lsQueryKeys` 레지스트리 사용)  
> **staleTime**: LS hooks는 자체 staleTime 미설정 — React Query 기본값(60s) 또는 caller의 `opts`에 의존

### 카테고리별 LS Hooks

#### 시세/호가 (14 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsOrderbook(symbol)` | Terminal(LsDataPanel) |
| `useLsPrice(symbol)` | Terminal(LsDataPanel), Strategy |
| `useLsPivot(symbol)` | Terminal(LsDataPanel) |
| `useLsTimeTrade(symbol)` | Terminal(LsDataPanel) |
| `useLsTradeChart(symbol)` | Terminal(LsDataPanel) |
| `useLsVolumeSurge()` | Market 보조 |
| `useLsAfterHoursExpected(symbol)` | Terminal 보조 |
| `useLsForeignInst(symbol)` | Terminal(LsDataPanel) |
| `useLsTradeDetail(symbol)` | Terminal(LsDataPanel) |
| `useLsTradeStrength(symbol)` | Strategy |
| `useLsCurrent(symbol)` | Terminal(LsTerminalEnhanced) |
| `useLsMultiTime(symbol)` | Terminal(LsTerminalEnhanced) |
| `useLsManagedStocks()` | Dashboard(`staleTime:300s` — 관리종목 겹침 알림) |
| `useLsWarningStocks()` | Dashboard(`staleTime:300s` — 경고종목 겹침 알림) |

#### 차트 (5 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsStockChart(symbol,params)` | Strategy, Terminal(LsTerminalEnhanced) |
| `useLsTickChart(symbol)` | Terminal(LsTerminalEnhanced) |
| `useLsMinuteChart(symbol)` | Terminal(LsTerminalEnhanced) |
| `useLsWeeklyMonthlyChart(symbol)` | Terminal(LsTerminalEnhanced) |
| `useLsPriceTimeseries(symbol)` | Terminal(LsTerminalEnhanced) |

#### 순위/랭킹 (12+ hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsPriceChange(params)` | Market(LsConditionSearchPanel) |
| `useLsVolumeRank(params)` | Market(LsConditionSearchPanel) |
| `useLsAmountRank(params)` | Market(LsConditionSearchPanel) |
| `useLsPriceSurge(params)` | Market(LsConditionSearchPanel) |
| `useLsPriceDrop(params)` | Market(LsConditionSearchPanel) |
| `useLsTickCount(params)` | Market(LsConditionSearchPanel) |
| `useLsThemeGroup()` / `useLsThemeSearch(query)` | Market 보조 |
| `useLsConditionList()` / `useLsStockSearch(query)` | Market(LsConditionSearchPanel) |
| `useLsChangeRatioRank(params)` / `useLsExpectedVolumeRank(params)` | Market 보조 |
| `useLsGroupList()` | Market 보조 |

#### 투자정보 (6 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsFinancial(symbol)` / `useLsFinancialRatio(symbol)` | Terminal(LsDataPanel), Strategy |
| `useLsCompany(symbol)` | Terminal(LsDataPanel) |
| `useLsNewsStock(symbol)` | Terminal(LsDataPanel) |
| `useLsConsensus(symbol)` | Intelligence(ConsensusTab) |
| `useLsCredit(symbol)` | Market(ShortSellCreditPanel) |

#### 업종 (5 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsIndustryList()` / `useLsIndustryMaster(code)` / `useLsIndustryPrice(code)` | Market 보조 |
| `useLsIndustryDailyChart(code)` / `useLsIndustryCompare(code)` | Market 보조 |

#### 공매도/기타 (3 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsShortSell(symbol)` | Market(ShortSellCreditPanel) |
| `useLsBrokerTrade(symbol)` | Market 보조 |
| `useLsNews()` | Intelligence 보조 |

#### ELW/ETF (9 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsElwCurrent(sym)` / `useLsElwSensitivity(sym)` / `useLsElwSearch()` / `useLsElwVolumeRank()` / `useLsElwUnderlying(sym)` | Market(EtfElwPanel) |
| `useLsEtfCurrent(sym)` / `useLsEtfNav(sym)` / `useLsEtfComponents(sym)` / `useLsEtfTrackingError(sym)` | Market(EtfElwPanel) |

#### 선물/옵션 (7 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsFuturesPrice(sym)` / `useLsFuturesOrderbook(sym)` | DerivativesTradingPanel 보조 |
| `useLsOptionMatrix()` / `useLsOptionGreeks(sym)` / `useLsOptionOi()` | DerivativesTradingPanel 보조 |
| `useLsFuturesInvestor()` / `useLsFuturesMaster()` | Market 보조 |

#### 해외 (5 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsOverseasPrice(ex,sym)` / `useLsOverseasDailyChart(ex,sym)` | OverseasTradingPanel 보조 |
| `useLsOverseasFuturesPrice(sym)` / `useLsOverseasFuturesSummary()` / `useLsOverseasFuturesSearch(query)` | OverseasFuturesPanel 보조 |

#### 섹터 (3 hooks)
| Hook | 사용 위치 |
|------|----------|
| `useLsSectorList()` / `useLsSectorStocks(code)` / `useLsSectorPrice(code)` | Market |

---

## 14. 페이지별 API 의존관계 상세

> 각 페이지에서 실제 호출하는 모든 Hook과 정확한 파라미터

### 14.1 Dashboard (`/dashboard`)

```
┌─────────────────────────────────────────────────────────────┐
│ Backend REST (5)                                             │
│  useUnifiedPositions()                                       │
│  useStrategies()                                             │
│  useFilledOrders(200)                                        │
│  useOrderHistory(5, {refetchInterval: 30_000})               │
│  useEquityCurve(30, {staleTime: 300_000})                    │
├─────────────────────────────────────────────────────────────┤
│ Backend REST — 조건부 (2)                                    │
│  useMarketSentiment({staleTime:120s, refetchInterval:60s})   │
│  useBotStatus({refetchInterval:30s, enabled:!='disconnected'})│
│  useLatestNews(1, 48, 5, {staleTime: 120_000})               │
├─────────────────────────────────────────────────────────────┤
│ KIS (3)                                                      │
│  useKisBalance({staleTime: 120_000})                         │
│  useKisCcnl({staleTime: 60_000})                             │
│  useKisAccountFull({staleTime: 120_000})                     │
├─────────────────────────────────────────────────────────────┤
│ LS (2)                                                       │
│  useLsManagedStocks({staleTime: 300_000})                    │
│  useLsWarningStocks({staleTime: 300_000})                    │
├─────────────────────────────────────────────────────────────┤
│ Stores: useTradingStore, useServiceStatus('websocket','bot') │
└─────────────────────────────────────────────────────────────┘
```

### 14.2 Terminal (`/terminal`)

```
┌─────────────────────────────────────────────────────────────┐
│ 항상 활성 (7)                                                │
│  usePositions(), useUnifiedPositions()                       │
│  useStockHistory(selectedSymbol, chartTimeframe)             │
│  useOpenOrders(), useOrderHistory()                          │
│  useStockNames(orderSymbols + selectedSymbolArr)             │
│  useWatchlist()                                              │
├─────────────────────────────────────────────────────────────┤
│ 탭별 조건 활성화 (bottomTab)                                  │
│  market: useMarketOverview, useMarketGainers/Losers/Active   │
│  kis-investor: useKisInvestor, useKisMember,                 │
│    useKisProgramByStock, useKisDailyCreditBalance,           │
│    useKisOvertimePrice                                       │
│  fundamentals: useKisAsking, useKisDaily, useKisTimeChart,   │
│    useKisDailyChart, useKisVolumePower, useKisConclusionTime,│
│    useKisQuoteBalance                                        │
│  news: useLatestNews(1, 24, 20, {refetchInterval: 60_000})  │
├─────────────────────────────────────────────────────────────┤
│ KIS 항상 (3)                                                 │
│  useKisQuote(sym, {staleTime:10s, refetchInterval:15s})      │
│  useKisQuoteV2(sym, {staleTime:10s})                         │
│  useKisInterestGroups({staleTime:60s})                       │
├─────────────────────────────────────────────────────────────┤
│ WebSocket (3)                                                │
│  useStockPriceStream(selectedSymbolArr)                      │
│  useStockPriceStream(marketStockSymbols) — market탭 only     │
│  useOrderWebSocket({onOrderEvent})                           │
├─────────────────────────────────────────────────────────────┤
│ Mutations: usePlaceOrder, useModifyOrder, useCancelOrder,    │
│  useKisOrderCash, useKisOrderCancel, useAddToWatchlist       │
├─────────────────────────────────────────────────────────────┤
│ Dynamic: OverseasTradingPanel, DerivativesTradingPanel,      │
│  BondsTradingPanel, LsDataPanel, LsTerminalEnhanced         │
└─────────────────────────────────────────────────────────────┘
```

### 14.3 Intelligence (`/intelligence`)

```
┌─────────────────────────────────────────────────────────────┐
│ 항상 활성 (5)                                                │
│  useMarketStatus({refetchInterval: 60s})                     │
│  useMarketOverview({refetchInterval: 30s})                   │
│  useMarketSentiment({refetchInterval: 60s})                  │
│  useAILatestNews({limit:5,hours:6},{staleTime:120s})         │
│  useWatchlist({staleTime: 60s})                              │
├─────────────────────────────────────────────────────────────┤
│ 검색 연동 (2)                                                │
│  useNewsSuggest(debounced, {enabled:len>=2 && tab==='news'}) │
│  useSearchStocks(debounced, 8, {enabled:len>=1 && tab!==news})│
├─────────────────────────────────────────────────────────────┤
│ Prediction (1)                                               │
│  usePredictionBatchScores(watchlistSymbols, 30, {enabled:len>0})│
├─────────────────────────────────────────────────────────────┤
│ 서브탭별 dynamic components (3탭 + 위젯):                     │
│  briefing→BriefingTab, news→NewsTab+CalendarTab,             │
│  ai→AIAnalysisTab+ConsensusTab+Recommendations+Prediction   │
│     +OpportunitiesTab+ScannerTab (단일 통합 페이지)           │
│  + 위젯: SentimentTrendChart, WatchlistAISummary,            │
│    SignalRadarChart, ForecastChart, AnomalyAlertPanel,        │
│    CandlestickMiniChart, InstitutionalFlowChart,             │
│    MultiTimeframePanel, OrderBookDepth, DisclosureTimeline,  │
│    VolatilityBand, StockComparisonView                       │
└─────────────────────────────────────────────────────────────┘
```

### 14.4 Market (`/market`)

```
┌─────────────────────────────────────────────────────────────┐
│ 항상 활성 (4)                                                │
│  useMarketOverview({refetchInterval: 30s})                   │
│  useMarketGainers(50, stockPeriod, {refetchInterval: 30s})   │
│  useMarketLosers(50, stockPeriod, {refetchInterval: 30s})    │
│  useMarketActive(50, stockPeriod, {refetchInterval: 30s})    │
├─────────────────────────────────────────────────────────────┤
│ 탭별 활성화 (activeTab 조건)                                  │
│  sectors: useMarketSectors, useSectorRotation                │
│  heatmap: useMarketHeatmap                                   │
│  macro: useYieldCurve, useHistoricalSpread(30)               │
│  calendar: useEconomicCalendar(start, end)                   │
│  flow: useInstitutionalFlow(undefined, flowDays)             │
├─────────────────────────────────────────────────────────────┤
│ KIS 순위 — kis-ranking 탭 + kisRankSub (13 hooks)            │
│  fluctuation→useKisFluctuationDetail                         │
│  volume→useKisVolumeSurge                                    │
│  highlow→useKisNewHighlow ...                                │
│  (각 서브탭에서 1개씩만 enabled)                               │
├─────────────────────────────────────────────────────────────┤
│ WebSocket (1)                                                │
│  useStockPriceStream(symbolsToSubscribe) — top 20 visible    │
├─────────────────────────────────────────────────────────────┤
│ Dynamic: MarketHeatmapTab, EtfElwPanel, ShortSellCreditPanel,│
│  LsConditionSearchPanel, WsTypesPanel                        │
└─────────────────────────────────────────────────────────────┘
```

### 14.5 Portfolio (`/portfolio`)

```
┌─────────────────────────────────────────────────────────────┐
│ 항상 활성 (2)                                                │
│  useUnifiedPositions()                                       │
│  useEquityCurve(equityPeriod, {enabled:source==='balance'})  │
│  usePnLReport({start,end}, {enabled:source==='pnl'})        │
├─────────────────────────────────────────────────────────────┤
│ KIS (KisBalanceTab 서브탭)                                    │
│  useKisBalance(), useKisCcnl(), useKisDailyCcld()            │
├─────────────────────────────────────────────────────────────┤
│ WebSocket (3)                                                │
│  usePositionWebSocket({onPositionEvent})                     │
│  useAccountWebSocket({onAccountEvent})                       │
│  useSocket().subscribe/unsubscribe — price stream            │
├─────────────────────────────────────────────────────────────┤
│ Dynamic: RiskDashboard, ReportsPage, RebalancePage,          │
│  LazyCorrelationMatrixPanel, DividendTab, PortfolioRiskEnhanced│
├─────────────────────────────────────────────────────────────┤
│ Stores: useRealtimeStore({prices}), useServiceStatus         │
└─────────────────────────────────────────────────────────────┘
```

### 14.6 Strategy (`/strategy`)

```
┌─────────────────────────────────────────────────────────────┐
│ 항상 활성 (4)                                                │
│  useStrategies(), useStrategiesPerformance(strategyIds)      │
│  useStockNames(strategySymbols)                              │
│  useBotSentiment() — AIStrategyInsights                      │
├─────────────────────────────────────────────────────────────┤
│ 서브탭별                                                     │
│  bt-history: useBacktestHistory()                            │
│  tools > journal: useJournalEntries()                        │
│  bot: useBotDirectStatus, useBotPositions, useBotJournal,    │
│      useBotRiskStatus                                        │
│  logs: useRecentLogs({limit:50}, {refetch:5s when active})   │
├─────────────────────────────────────────────────────────────┤
│ KIS (상세 패널)                                               │
│  useKisQuote, useKisVolumePower, useKisVolumeSurge,          │
│  useKisProgramToday, useKisIndexCategory                     │
│ LS (상세 패널)                                                │
│  useLsStockChart, useLsTradeStrength                         │
├─────────────────────────────────────────────────────────────┤
│ Mutations (13): useCreate/Update/Delete/Start/Stop/Pause     │
│  Strategy, useRunBacktest, useOptimize, useStartBot,         │
│  useStopBot, useSetBotMode, useSimulateExecution,            │
│  useCalculatePositionSize                                    │
├─────────────────────────────────────────────────────────────┤
│ Dynamic: BotPage, PaperTradingPage, JournalPage,             │
│  PositionSizingPanel, AlgoExecutionPanel                     │
└─────────────────────────────────────────────────────────────┘
```

### 14.7 Recommendations (`/recommendations`)

```
┌─────────────────────────────────────────────────────────────┐
│ Backend REST (7)                                             │
│  useCrawlerRecommendations(), useSentimentRecent(sym, 15)    │
│  useDisclosures(sym, 90), useStockHistory(sym)               │
│  useSentimentSummary(sym, 7), useInstitutionalFlow(sym, 30)  │
│  useUnifiedPositions()                                       │
├─────────────────────────────────────────────────────────────┤
│ KIS (4)                                                      │
│  useKisQuote(selectedSymbol)                                 │
│  useKisFinanceRatio(sym), useKisDividendRate(sym)            │
│  useKisExpClosing(sym), useKisKsdDividend(sym)               │
├─────────────────────────────────────────────────────────────┤
│ Mutations: usePlaceOrder, useAnalyzeStock                    │
│ Store: useTradingStore (navigate to terminal)                │
└─────────────────────────────────────────────────────────────┘
```

### 14.8 Other Pages

| 페이지 | Hooks 코어 | KIS | LS | WS | Mutations | Store |
|--------|-----------|-----|----|----|-----------|-------|
| **Prediction** | `usePredictionScore`, `usePredictionForecast(sym,5)`, `usePredictionAnomalies`, `useStockNames` | — | — | — | `usePredictionBatchScoresMutation` | — |
| **Settings** | `useUserProfile`, `useUserPreferences`, `useNotificationSettings`, `usePriceAlerts`, `useNotifications(filter)` | — | — | — | `useUpdateProfile`, `useUpdatePreferences`, `useSendTelegramTest`, `useCreatePriceAlert`, `useDeletePriceAlert`, `useMarkAllRead`, `useKISConnectionTest` | `useUserSettingsStore`, `useThemeStore` |
| **Admin** | 20 system/admin queries (see §11.8): `useMetricsSummary(5s)`, `useAdminHealth(10s)`, `useSystemConnections(10s)`, `useSystemAlerts(15s)`, `useBotStatus(10s)`, `useCircuitBreakerStatus(5s)`, `useCircuitBreakerEvents`, `useTradingLockStatus(10s)`, `useAdminUsers`, `useDLQTasks(15s)`, `useCrawlerScheduler`, `usePipelineRuns`, `useCrawlerNewsHealth` | `useKisMarketTime`, `useKisHoliday` | — | — | 14 mutations: `useForceOpenCB`, `useResetCB`, `useResetAllCB`, `useSetTradingLock`, `useUpdateUserRole`, `useReplayDLQ`, `useFlushCache`, `useTriggerESSync`, `useMaintenanceMode`, `useUpdateConfig`, `useTriggerCrawlerTask`, `useRunRecommendationPipeline`, `useTriggerNewsCrawl`, `useSendTelegramTest` | — |
| **Status** | `useSystemConnections(30s)`, `useSystemAlerts(60s)`, `useSystemVersion(5m)` | — | — | — | — | `useAllServices()` (connection-store) |
| **Bot** | `useBotStatus(30s)`, `useBotMode(10s)`, `useBotSentiment`, `useBotRiskStatus`, `useRecentLogs(5s)` | — | — | — | `useStartBot`, `useStopBot`, `useSetBotMode` | `useServiceStatus('tradingBot')` |
| **Journal** | `useNotes`, `useNoteSummary`, `useJournalEntries`, `useStockNames` | — | — | — | `useCreateNote`, `useUpdateNote`, `useDeleteNote`, `useTogglePinNote`, `useArchiveNote`, `useCreateJournalEntry`, `useUpdateJournalEntry`, `useDeleteJournalEntry` | — |
| **Paper** | `useAccountBalance`, `useBotDirectStatus(5s)`, `useBotPositions(5s)`, `useBotJournal(paginated)`, `useStockNames` | — | — | — | — | — |
| **Rebalance** | `usePortfolioSummary`, `useStockNames` | — | — | — | `useRebalance` | — |
| **Reports** | `usePnLCalendar(year)` | — | — | — | `useExportOrders`, `useExportTrades`, `useExportPositions`, `useExportPortfolio`, `useExportPnL` | — |
| **Login** | — | — | — | — | `authApi.login()` → `authApi.getCurrentUser()` | `useAuthStore.setUser` |

---

## 15. 인증 & 에러 처리 패턴

### JWT 토큰 플로우

```
POST /api/v1/auth/login { username, password }
  → Response: { access_token, refresh_token, token_type }
  → tokenStorage.set(access, refresh)
  → GET /api/v1/auth/me → setUser(user)
  → role-based redirect: admin→/settings, trade→/terminal, read→/dashboard

모든 API 호출:
  → Authorization: Bearer {access_token} 자동 주입 (Axios interceptor)
  → 401 발생 시:
    → refreshTokenOnce() (공유 Promise — thundering herd 방지)
      → POST /api/v1/auth/refresh { refresh_token }
      → 성공: 새 access_token 저장, failed queue 재시도
      → 실패 (401): tokenStorage.clear() → redirect /login

로그아웃:
  POST /api/v1/auth/logout — 현재 세션만
  POST /api/v1/auth/logout-all — 모든 디바이스
```

### Auto-Refetch 등급 분류

| 등급 | refetchInterval | 대상 Hook | 목적 |
|------|----------------|-----------|------|
| **Critical** | 5s | `useRecentLogs` | 실시간 로그 모니터링 |
| **High** | 10s | `useBotStatus`, `useBotRiskStatus`, `useTradingLockStatus`, `useOpenOrders` | 봇/주문 상태 |
| **Medium** | 15s | `useDetailedHealth`, `useMetricsSummary`, `useSystemAlerts`, `useAlertSummary`, `useAlerts`, `useDLQTasks`, `useCircuitBreakerStatus` | 시스템 모니터링 |
| **Normal** | 30s | `useAccountBalance`, `usePositions`, `useBotPositions`, `useBotSentiment`, `useMarketOverview`, `useDashboardSummary`, `useSystemConnections`, `useCrawlerLogs` | 데이터 갱신 |
| **Slow** | 60s | `usePortfolioSummary`, `useMarketSentiment`, `useLatestNews` | 주기적 갱신 |
| **None** | staleTime만 | 대부분의 조회 hooks | 수동 리패치 |

### Query Invalidation 체인 (Mutation → 캐시 무효화)

```
usePlaceOrder 성공
  → invalidate: ['trading', 'orders'], accountBalance(), positions(), portfolio()

useCancelOrder 성공
  → invalidate: ['trading', 'orders'], accountBalance(), positions(), portfolio()

useModifyOrder 성공
  → invalidate: openOrders(), orderHistory()

useStartStrategy / useStopStrategy / usePauseStrategy 성공
  → invalidate: strategy(id), strategies()

useRebalance 성공
  → invalidate: positions(), portfolio(), accountBalance()

useAccountSync 성공
  → invalidate: accountBalance(), positions(), portfolio()

WebSocket orderEvent 수신
  → invalidate: ['trading', 'orders'], accountBalance(), positions(), portfolio()
  → addNotification() via ui-store

WebSocket positionEvent 수신
  → invalidate: portfolio(), positions(), accountBalance()

KIS Mutations (주문/채권/선물/해외)
  → invalidation 없음 — caller가 수동 refetch 책임
```

### Query Key 패턴 (주요)

```typescript
queryKeys = {
  // Stock
  stockHistory: (symbol, tf) => ['stocks', symbol, 'history', tf],
  stockFinancials: (symbol, period) => ['stocks', symbol, 'financials', period],
  
  // Trading
  accountBalance: () => ['trading', 'balance'],
  positions: () => ['trading', 'positions'],
  openOrders: () => ['trading', 'orders', 'open'],
  orderHistory: (limit) => ['trading', 'orders', 'history', limit],
  
  // Market
  marketOverview: () => ['market', 'overview'],
  marketSentiment: () => ['market', 'sentiment'],
  orderBook: (symbol) => ['market', 'orderbook', symbol],
  
  // Bot
  botStatus: () => ['bot', 'status'],
  botRiskStatus: () => ['bot', 'risk-status'],
  
  // Portfolio
  portfolio: () => ['portfolio'],
  equityCurve: (days) => ['reports', 'equity-curve', days],
  
  // Prediction
  predictionScore: (symbol) => ['prediction', 'score', symbol],
  predictionForecast: (symbol, days) => ['prediction', 'forecast', symbol, days],
}

kisQueryKeys = {
  quote: (symbol) => ['kis', 'quote', symbol],
  asking: (symbol) => ['kis', 'asking', symbol],
  investor: (symbol) => ['kis', 'investor', symbol],
  kisBalance: () => ['kis', 'account', 'balance'],
  // ... 모든 KIS hook에 대해 유사 패턴
}

lsQueryKeys = {
  price: (symbol) => ['ls', 'price', symbol],
  orderbook: (symbol) => ['ls', 'orderbook', symbol],
  // ... 모든 LS hook에 대해 유사 패턴
}
```

---

## 16. 재사용 UI 패턴

### 16.1 데이터 테이블 패턴

모든 데이터 테이블 컴포넌트에 공통 적용되는 패턴:

| 기능 | 구현 | 적용 범위 |
|------|------|----------|
| 컬럼 정렬 | 헤더 클릭 → ASC/DESC 토글, 3-state (asc→desc→none) | 주문내역, 포지션, DLQ, 매매일지 |
| 컬럼 숨기기 | ColumnVisibility 드롭다운 → 체크박스 토글 | Terminal, Market 테이블 |
| 고정 헤더 | `position: sticky; top: 0` + z-index | 모든 스크롤 테이블 |
| 페이지네이션 | `[◄ Prev] Page X of Y [Next ►]` + page size 선택 (10/20/50) | BatchScan, DLQ, BotJournal |
| 가상화 | `react-virtuoso` 또는 `@tanstack/react-virtual` — 1,000+ 행 | Market 랭킹, 주문내역 전체 |
| 행 확장 | 클릭/아코디언 → 상세 정보 패널 | 포지션, 전략 일지 |
| 다중 선택 | 체크박스 + "전체 선택" + 벌크 액션 | DLQ 재실행, 알림 읽음 처리 |
| 빈 상태 | 데이터 없을 때 아이콘 + 안내 메시지 + CTA 버튼 | 모든 테이블 |

### 16.2 폼 & 입력 패턴

| 패턴 | 컴포넌트 | 적용 위치 |
|------|----------|----------|
| 금액 입력 | Number input + `toLocaleString('ko-KR')` 포맷 + 원 단위 정수 처리 | Terminal 주문, 리밸런싱, 가격 알림 |
| 수량 스피너 | Number input + ▲▼ + max/min 제한 (보유수량, 최소 주문수량) | Terminal 주문 |
| 종목 검색 | `StockSymbolCombobox` — debounce 300ms, fuzzy search, `formatStockLabel` 표시 | Terminal, Journal, 리밸런싱, 가격 알림 |
| 날짜 범위 | DateRangePicker (시작일 ~ 종료일) + 사전 설정 (1주/1월/3월/1년) | Reports Export, PnL 캘린더 |
| 소수점 정밀도 | 가격: 소수점 없음 (KRW) / 소수점 2자리 (USD) | 모든 금액 표시 |
| 확인 다이얼로그 | `AlertDialog` — 제목 + 설명 + [취소]/[확인] | 주문, 삭제, 봇 모드 전환, 캐시 플러시 |

### 16.3 차트 & 시각화 패턴

| 차트 유형 | 라이브러리 | 적용 | 인터랙션 |
|----------|-----------|------|---------|
| 캔들스틱 | lightweight-charts / Recharts | Terminal SmartChart | 실시간 WS 업데이트, 줌/팬, 기간 전환 |
| 영역 차트 (Area) | Recharts | EquityCurve, ForecastChart | hover: crosshair + tooltip, Period 전환 |
| 막대 차트 (Bar) | Recharts | SignalBreakdown, 거래량 | hover: tooltip, 클릭: 상세 |
| 히트맵 | Custom (div grid) | MarketHeatmap, PnLCalendar, PortfolioHeatmap | 색상 강도=값 크기, hover: tooltip, 클릭: 상세 |
| 게이지 (원형) | Custom SVG | ScoreGauge (Prediction) | 색상: ≥70 green, ≥40 yellow, <40 red |
| 미니 스파크라인 | Recharts (no axis) | 테이블 내 인라인 추세선 | hover만 |
| 트윈 Y축 | Recharts ComposedChart | 가격 + 거래량 동시 표시 | 독립 축 스케일 |

**공통 차트 기능:**
- `chartColorScheme` 연동 (default/colorblind/monochrome)
- `reduceMotion` true 시 애니메이션 비활성화
- `chartDefaults` (gridLines, crosshair, volume) 적용
- 반응형: 모바일에서 축소 + 터치 제스처 지원

### 16.4 모달 & 다이얼로그 패턴

| 유형 | 컴포넌트 | 트리거 | 내용 |
|------|----------|--------|------|
| 확인 다이얼로그 | `AlertDialog` | 파괴적 액션 (삭제, 플러시, 긴급 정지) | 제목 + 경고 메시지 + [취소]/[확인] |
| 주문 확인 | `OrderConfirmDialog` | 매수/매도 버튼 | 종목명, 수량, 예상가, 예상 수수료 미리보기 |
| 전략 생성 위저드 | Step modal (3단계) | `/strategy/new` | ① 유형 선택 → ② 파라미터 → ③ 종목/기간 |
| Quick Buy | `QuickBuyDialog` | Recommendations "매수" 버튼 | 수량, 주문 유형 선택 → 즉시 주문 |
| 컨텍스트 메뉴 | Right-click menu | 테이블 행 우클릭 | 편집, 삭제, 터미널에서 열기 |

**공통 모달 규칙:**
- 포커스 트랩 (`aria-modal="true"`)
- ESC 키로 닫기
- Overlay 클릭으로 닫기 (확인 다이얼로그 제외)
- 모바일: bottom sheet 변환

### 16.5 반응형 디자인 패턴

#### 브레이크포인트

| 이름 | 범위 | 레이아웃 |
|------|------|---------|
| mobile | < 768px | 단일 컬럼, 하단 네비 바, 사이드바 → 드로어 |
| tablet | 768px ~ 1024px | 2컬럼, 축소된 사이드바 |
| desktop | > 1024px | 전체 사이드바, 3컬럼 그리드 |

#### 컴포넌트별 반응형 변환

| 데스크톱 | 모바일 |
|---------|--------|
| Sidebar (w-64 고정) | Drawer (Sheet 오버레이, 햄버거 메뉴) |
| 상단 Topbar | 축소 (로고 + 햄버거 + 알림만) |
| 4-column 카드 그리드 | 1-column 수직 스택 |
| 데이터 테이블 (전체 컬럼) | 카드 뷰 (핵심 데이터만) 또는 수평 스크롤 |
| 3-panel ResizablePanel (Terminal) | 탭 전환 방식 (차트/주문/정보 탭) |
| 모달 다이얼로그 | Bottom Sheet |
| Navigation (좌측 사이드바 7개 메뉴) | 하단 4+1 아이콘 바 (대시보드/터미널/포트/더보기...) |
| Market 히트맵 (전체) | 수평 스크롤 + 핀치 줌 |
| Settings Mega-Tab (가로 탭) | 수직 아코디언 |

### 16.6 토스트 & 알림 패턴

| 유형 | 위치 | 지속 시간 | 아이콘 |
|------|------|----------|-------|
| 성공 | 우상단 | 3s | ✅ |
| 에러 | 우상단 | 5s (수동 닫기 가능) | 🔴 |
| 경고 | 우상단 | 4s | ⚠️ |
| 정보 | 우상단 | 3s | ℹ️ |
| WebSocket 이벤트 | 우상단 | 4s | 이벤트별 아이콘 |

**규칙:**
- 동시 최대 3개 토스트 표시
- 스택 방식 (최신이 위)
- 마우스 hover 시 auto-dismiss 일시 정지
- `aria-live="assertive"` (role="alert")

### 16.7 로딩 상태 패턴

| 상황 | 표시 | 구현 |
|------|------|------|
| 페이지 로드 | loading.tsx 스켈레톤 | Suspense boundary |
| 컴포넌트 로드 (Lazy) | 인라인 스켈레톤 | `React.lazy()` + fallback |
| 데이터 fetch 중 | 카드/테이블 스켈레톤 | `isLoading` → Skeleton 컴포넌트 |
| Mutation 진행 중 | 버튼 disabled + 스피너 | `isPending` → `<Loader2 className="animate-spin" />` |
| WebSocket 연결 중 | "연결 중..." 배지 | `isConnecting` 상태 |
| 빈 데이터 | 아이콘 + 안내 메시지 + CTA | `data?.length === 0` → EmptyState |
| 에러 | 에러 카드 + 재시도 버튼 | `isError` → ErrorCard + `refetch()` |

### 16.8 트레이딩 특화 UI/UX 명세 (Trading UX Guidelines)

#### 1. 가독성 및 마이크로 인터랙션 (Micro-interactions)

##### Tabular Nums — 숫자 떨림 방지

```css
/* globals.css 또는 tailwind 유틸리티 */
.tabular-nums {
  font-variant-numeric: tabular-nums;
}
```

**적용 대상:** 시세, 잔고, 호가, 수량, PnL, 수익률 등 **자주 변경되는 모든 숫자 컴포넌트**

| 컴포넌트 | 적용 요소 | 이유 |
|----------|----------|------|
| OrderBook (호가창) | 가격, 잔량 모든 셀 | 초당 수십 회 변경 → 고정폭 없으면 좌우 떨림(Jittering) 심각 |
| Positions Table | 현재가, PnL, 수익률 | 실시간 WS 업데이트 시 컬럼 정렬 유지 |
| StatCards (Dashboard) | 총자산, P&L, 승률 | 숫자 변경 시 카드 크기 변동 방지 |
| SmartChart 가격 표시 | 현재가, 거래량 | 차트 위 텍스트 안정화 |
| BatchScanTable | 점수, 신뢰도 | 정렬 상태에서 시각적 안정성 |

##### Tick Flashing — 시세 변동 플래시 효과

```css
/* 한국 주식시장 색상 표준 */
@keyframes flash-up {
  0% { background-color: rgba(239, 68, 68, 0.2); }   /* Red — 상승 */
  100% { background-color: transparent; }
}
@keyframes flash-down {
  0% { background-color: rgba(59, 130, 246, 0.2); }   /* Blue — 하락 */
  100% { background-color: transparent; }
}

.flash-up { animation: flash-up 0.3s ease-out; }
.flash-down { animation: flash-down 0.3s ease-out; }
```

**적용 규칙:**

| 데이터 소스 | 비교 기준 | 상승 | 하락 | 보합 |
|-----------|----------|------|------|------|
| WS 체결가 (국내) | 직전 체결가 | 빨간 플래시 + `text-red-500` | 파란 플래시 + `text-blue-500` | 없음 |
| WS 호가 변경 | 직전 호가 | 빨간 플래시 | 파란 플래시 | 없음 |
| 해외 주식 | 직전 체결가 | **초록 플래시** + `text-green-500` | 빨간 플래시 + `text-red-500` | 없음 |

> **주의:** 국내(한국)와 해외(미국/유럽)의 상승/하락 색상이 반대임. 시장 컨텍스트에 따라 색상 자동 전환.

##### 스파크라인(Sparkline) 전면 배치

| 위치 | 데이터 | 형태 |
|------|--------|------|
| Watchlist 각 종목 행 | 최근 20틱 체결가 | 미니 라인차트 (w-16, h-6, no axis) |
| Positions Table 각 행 | 당일 분봉 종가 | 미니 영역차트 (w-20, h-8, 포지션 색상) |
| Dashboard StatCards | 보유 포트폴리오 밸류 7일 추이 | 미니 라인차트 (카드 하단) |
| Market 랭킹 테이블 | 당일 분봉 | 미니 라인차트 (각 행 우측) |

```tsx
// 구현: Recharts 미니 스파크라인 (축 없음)
<ResponsiveContainer width={64} height={24}>
  <LineChart data={recentTicks}>
    <Line type="monotone" dataKey="price" stroke={trend > 0 ? '#ef4444' : '#3b82f6'}
          dot={false} strokeWidth={1.5} />
  </LineChart>
</ResponsiveContainer>
```

#### 2. 워크스페이스 확장성 (Workspace)

##### Tear-off 창 분리 (Pop-out Window)

```
Terminal 레이아웃:
┌─────────────────────────────────────┐
│ SmartChart              [📌][⬛][↗]│  ← ↗ Pop-out 아이콘
├─────────────────────────────────────┤
│ OrderBook               [📌][⬛][↗]│
├─────────────────────────────────────┤
│ OrderEntry              [📌][⬛][↗]│
└─────────────────────────────────────┘

↗ 클릭 시:
  → window.open() 으로 독립 팝업 창 생성
  → URL: /terminal/popout?widget=chart&symbol=005930
  → 독립 QueryClient + WS 구독 유지
  → 메인 창과 BroadcastChannel API로 종목 선택 동기화
```

**지원 위젯:**

| 위젯 | Pop-out URL | 독립 WS 구독 |
|------|-----------|------------|
| SmartChart | `/terminal/popout?widget=chart&symbol={sym}` | ✅ (시세 스트림) |
| OrderBook | `/terminal/popout?widget=orderbook&symbol={sym}` | ✅ (호가 스트림) |
| 체결 내역 | `/terminal/popout?widget=trades&symbol={sym}` | ✅ (체결 스트림) |
| 뉴스 | `/terminal/popout?widget=news&symbol={sym}` | ✗ (폴링) |

##### Layout Persistence (레이아웃 저장/복구)

```typescript
// localStorage key: 'terminal-layout-v1'
interface SavedLayout {
  panels: {
    leftWidth: number      // ResizablePanel left %
    rightWidth: number     // ResizablePanel right %
    bottomHeight: number   // ResizablePanel bottom %
  }
  activeBottomTab: string  // 마지막 선택 Mega-Tab ID
  activeRightTab: string   // 마지막 선택 Right Panel Tab ID
  columnVisibility: Record<string, boolean>  // 테이블 컬럼 숨김 상태
  popoutWindows: string[]  // 현재 열린 pop-out 위젯 목록
}

// 저장 시점: debounce 500ms (패널 리사이즈, 탭 전환 시)
// 복구 시점: page mount 시 localStorage에서 로드 → default fallback
```

**페이지별 독립 저장:**

| 페이지 | localStorage key | 저장 항목 |
|--------|-----------------|----------|
| Terminal | `terminal-layout-v1` | 패널 비율, 활성 탭, 컬럼 상태 |
| Market | `market-layout-v1` | 활성 Mega-Tab, Sub-Tab, 필터, 기간 |
| Portfolio | `portfolio-layout-v1` | 활성 탭, 차트 기간, equity source |
| Intelligence | `intelligence-layout-v1` | 검색어, 활성 탭, 필터 |
| Strategy | `strategy-layout-v1` | 활성 탭, 선택된 전략 ID |

#### 3. 고급 인터랙션 (Advanced Trading UX)

##### 글로벌 우클릭 컨텍스트 메뉴

모든 종목 행(Row)에서 우클릭 시 표시되는 커스텀 컨텍스트 메뉴:

```
┌─────────────────────────────┐
│ 삼성전자(005930)             │
│ ─────────────────────────── │
│ 📈 차트로 이동               │  → useTradingStore.setSymbol → /terminal
│ 🔎 AI 심층 분석              │  → useAnalyzeStock.mutate(symbol)
│ ⭐ 관심종목 추가/제거         │  → useAddToWatchlist / useRemoveFromWatchlist
│ ─────────────────────────── │
│ 🟢 즉시 매수                 │  → QuickBuyDialog (원클릭 활성 시 즉시 실행)
│ 🔴 즉시 매도                 │  → QuickSellDialog (보유 종목일 때만 표시)
│ ─────────────────────────── │
│ 📋 종목코드 복사              │  → navigator.clipboard.writeText(symbol)
│ 🔗 KIS 종목정보 (새 탭)       │  → window.open(kisStockUrl)
└─────────────────────────────┘
```

**적용 위치:** Watchlist, Positions, Market 테이블, Recommendations 카드, Strategy 종목 목록

##### 원클릭 매매 토글 (Terminal 내)

```
Terminal 상단 또는 OrderEntryForm 내부:

┌──────────────────────────────────────────┐
│ [🔒 안전잠금]  ←→  [⚡ 원클릭 ON]        │
│                                          │
│ 안전잠금(기본): 모든 주문에 확인 다이얼로그  │
│ 원클릭 ON: 주문 즉시 실행 (확인 없음)      │
│                                          │
│ 전환 시: 3초간 빨간 경고 배너              │
│ "⚠ 원클릭 매매 활성화됨 — 주문 즉시 체결"  │
└──────────────────────────────────────────┘

// Store: useTradingStore.oneClickEnabled
// 토글 시: Settings의 one_click_enabled과 동기화 (useUpdatePreferences)
// UI: Terminal Topbar 우측에 항상 표시 — 현재 모드 시각적으로 구별
```

##### 차트 위 주문선 (Chart Trading)

```
SmartChart 내부:

┌──────────────────────────────────────────────────┐
│                                                  │
│  ─── ─── ─── 74,500 (미체결 매도: 10주) ─── ─── │  ← 점선, 빨간색
│                    ✕ [수정] [취소]                │  ← hover 시 액션 표시
│  ~~~~~~~~~~~~~ 차트 캔들 영역 ~~~~~~~~~~~~~~~~    │
│                                                  │
│  ━━━━━━━━━━━ 72,000 (보유 평균가: 10주) ━━━━━━━━ │  ← 실선, 노란색
│                    PnL: +₩25,000 (+3.5%)          │  ← 실시간 PnL 표시
│                                                  │
│  ─── ─── ─── 70,000 (미체결 매수: 5주) ─── ─── ─ │  ← 점선, 파란색
│                    ✕ [수정] [취소]                │
│                                                  │
└──────────────────────────────────────────────────┘

인터랙션:
  - 미체결 주문선 드래그: 새 가격으로 주문 정정 (useModifyOrder)
    → 원클릭 모드: 즉시 정정
    → 안전잠금 모드: 확인 다이얼로그
  - 주문선 우측 ✕: 주문 취소 (useCancelOrder)
  - 보유 평균가선: 드래그 불가 (정보 표시 전용)
  - 데이터 소스: useOpenOrders() + useUnifiedPositions()
```

#### 4. 시스템 신뢰도 표시 (Trust & Latency Indicators)

##### Latency & Heartbeat 표시

```
Topbar 또는 하단 상태바:

┌──────────────────────────────────────────────────┐
│ ... [WS 24ms 🟢] [API 89ms 🟢] [Last: 0.5s ago] │
└──────────────────────────────────────────────────┘

측정 방식:
  - WS Latency: ping/pong 메시지 왕복 시간 (5초마다 측정)
  - API Latency: 최근 5개 API 응답의 이동 평균
  - Last Update: 마지막 WS 메시지 수신 이후 경과 시간
```

| 지연 상태 | WS Latency | 표시 |
|----------|-----------|------|
| 정상 | < 100ms | 🟢 녹색 숫자 |
| 지연 | 100ms~500ms | 🟡 노란색 숫자 + "지연" 라벨 |
| 심각 | > 500ms | 🔴 빨간색 숫자 + "불안정" 경고 |
| 연결 끊김 | N/A | 🔴 "연결 끊김" 텍스트 |

##### Stale Data 시각 경고

```
특정 종목의 WS 시세가 3초 이상 미수신 시:

정상 상태:
  72,500  (+3.5%)  ← 일반 텍스트 + 색상

Stale 상태 (3초 이상 미수신):
  72,500  (+3.5%) 🕐  ← opacity-50 + stale 아이콘
  "5초 전 데이터"       ← 마지막 수신 시간 표시 (hover tooltip)

5초 이상 미수신:
  72,500  (+3.5%) ⚠   ← opacity-30 + 경고 아이콘 + 빨간 테두리
  "데이터 지연 중"       ← 인라인 경고 텍스트

구현:
  const lastUpdateRef = useRef(Date.now())
  // WS 메시지 수신 시: lastUpdateRef.current = Date.now()
  // 1초마다 체크: Date.now() - lastUpdateRef.current > 3000 → stale class 적용
```

##### 비차단 에러 UX (Non-blocking Error)

§18.7의 Component-level ErrorBoundary와 연계:

```
Terminal 화면에서 뉴스 탭(NewsTab)에 API 에러 발생 시:

┌────────────────────────────────────────────────────┐
│ SmartChart ■ (정상 작동)         │ 주문 ■ (정상)    │
├────────────────────────────────────────────────────┤
│ [차트] [호가] [체결] [뉴스*] [AI] │                  │
│ ┌──────────────────────────────┐│                  │
│ │ ⚠ 뉴스 데이터를 불러올 수 없습│                  │
│ │   니다.                      ││ OrderEntry ■     │
│ │                              ││ (정상 작동)      │
│ │   [다시 시도]                ││                  │
│ └──────────────────────────────┘│                  │
└────────────────────────────────────────────────────┘

규칙:
  - 에러 발생 위젯만 에러 카드 표시
  - 나머지 위젯(차트, 주문, 호가)은 정상 작동 유지
  - * 에러 탭 이름에 경고 표시
  - 자동 재시도: 30초 후 자동 refetch (configurable)
```

---

## 17. 연결 모니터링 아키텍처

### `useConnectionMonitor()` — 중앙 서비스 헬스 폴링

**마운트 위치**: 루트 레이아웃 (`ConnectionMonitorBridge`)

#### 폴링 스케줄

| 서비스 | 엔드포인트 | 간격 | 상태 판단 |
|--------|-----------|------|----------|
| Backend | `GET /health` | 30s | 200 → connected, else → disconnected |
| DB + Redis + KIS + ES | `GET /health/detailed` | 60s | 각 서비스별 status 파싱 |
| TradingBot | `GET /api/v1/bot/status` | 30s | status alive → connected |
| Crawler | `GET {CRAWLER_URL}/health` | 60s | 200 → connected |
| WebSocket | SocketProvider 이벤트 | 이벤트 기반 | open → connected, close → disconnected |

#### Store 업데이트

```
connection-store.setServiceStatus(service, status, metadata)

Services: 'backend' | 'database' | 'redis' | 'kisApi' | 'elasticsearch' | 'websocket' | 'tradingBot' | 'crawler'
Status: 'connected' | 'degraded' | 'disconnected' | 'checking'
Metadata: { pool?, clients?, connections?, version?, error? }
```

#### 소비자 (Consumers)

| 컴포넌트 | Hook | 용도 |
|----------|------|------|
| Sidebar | `useServiceStatus('websocket')` | WS 연결 표시 |
| Dashboard | `useServiceStatus('websocket', 'tradingBot')` | 상태 배지 |
| BotPage | `useServiceStatus('tradingBot')` | 봇 쿼리 enabled 조건 |
| StatusPage | `useAllServices()` | 전체 서비스 상태 Grid |
| Admin | `useAllServices()` | SystemHealthDashboard 보조 |

---

## 18. 프론트엔드 코어 정책 및 최적화 명세

> 금융 트레이딩 플랫폼에서 반드시 준수해야 할 렌더링, 정밀도, 도메인 규칙, 성능 최적화 정책

### 18.1 Next.js App Router — RSC/CC 경계 및 Hydration 전략

#### RSC (Server Component) / CC (Client Component) 분리 원칙

```
[Server Component — RSC]
  ├── app/layout.tsx           ← 루트 레이아웃 (RSC, 'use client' 없음)
  ├── app/*/layout.tsx         ← 모든 route layout (RSC)
  ├── app/loading.tsx          ← 스켈레톤 (RSC — 정적)
  └── app/not-found.tsx        ← 404 (RSC — 정적)

[Client Component — CC]
  ├── app/*/page.tsx           ← 모든 page.tsx ('use client' 필수)
  ├── app/error.tsx            ← 에러 바운더리 ('use client' 필수)
  ├── app/providers.tsx        ← QueryClient + Theme + Socket 래퍼
  ├── components/**/*.tsx      ← 모든 인터랙티브 컴포넌트
  ├── stores/*.ts              ← Zustand stores (CC에서만 소비)
  └── lib/hooks/*.ts           ← React Query hooks (CC에서만 사용)
```

**설계 결정: 전면 CSR (Client-Side Rendering)**
- 이 플랫폼은 로그인 후 인증된 사용자만 접근하는 대시보드 형태
- SEO 불필요 → layout.tsx만 RSC, 나머지 모든 page는 `'use client'` CC로 처리
- **React Query Server Prefetch (`HydrationBoundary`, `dehydrate`) 사용하지 않음** — 모든 데이터 fetch는 클라이언트 사이드에서 발생
- 이유: 실시간 시세/WebSocket 의존 데이터가 대부분이라 서버 프리페치의 이점이 미미

#### Zustand Hydration 전략

```typescript
// 모든 persist store에 skipHydration: true 적용
// → SSR 시 default state 사용, 클라이언트 마운트 후 localStorage에서 rehydrate
// → hydration mismatch 방지

// stores/theme-store.ts, ui-store.ts, trading-store.ts, user-settings-store.ts
persist(stateCreator, {
  name: 'store-name',
  skipHydration: true,  // ← 필수
})

// StoreHydration 컴포넌트 (providers 내부)
// → useEffect에서 모든 persist store의 rehydrate() 호출
// → <html suppressHydrationWarning> 적용 (layout.tsx)
```

**규칙:**
- 새 Zustand persist store 생성 시 반드시 `skipHydration: true` 설정
- layout.tsx에 `'use client'` 추가 금지 — Provider 래핑은 `providers.tsx`에서만
- page.tsx에서 `async` 서버 함수 사용 금지 — 모든 데이터 fetch는 React Query 훅 사용

---

### 18.2 WebSocket 렌더링 최적화 및 쓰로틀링

#### 문제 정의

초당 수십~수백 건의 WS 메시지 (호가, 체결, 시세) → React setState 직접 호출 시 렌더링 프리징

#### 현재 구현된 방어 메커니즘

| 메커니즘 | 적용 위치 | 구현 상세 |
|----------|----------|----------|
| **RAF batching** | `candlestick-chart.tsx` | `pendingTickRef`에 최신 tick 저장 → `requestAnimationFrame`으로 **프레임당 1회만** lightweight-charts API 호출. 중간 tick은 드롭 |
| **Debounce** | `StockSymbolCombobox`, `IntelligencePage` | 검색 입력 300~350ms debounce (`useRef` + `setTimeout`) |
| **Zustand subscribe** | `realtime-store` | WS 이벤트 → Zustand store 업데이트 → 구독 컴포넌트만 선택적 리렌더링 (selector 기반) |

#### 추가 구현 필요 사항 (미구현 — 개발 시 필수)

##### 호가창(OrderBook) 쓰로틀링

```typescript
// OrderBookWidget에서 WS 호가 데이터를 받아 표시할 때:
// 1. WS 이벤트마다 setState 호출 금지
// 2. requestAnimationFrame 또는 throttle(100ms)로 UI 업데이트 제한

const orderbookRef = useRef<OrderBookData>(null)
const rafId = useRef<number | null>(null)

useEffect(() => {
  const unsubscribe = socket.subscribe('orderbook', (data) => {
    orderbookRef.current = data  // ref에만 저장 (리렌더 안 함)
    if (rafId.current === null) {
      rafId.current = requestAnimationFrame(() => {
        rafId.current = null
        setOrderbook(orderbookRef.current)  // 프레임당 1회만 setState
      })
    }
  })
  return () => { unsubscribe(); if (rafId.current) cancelAnimationFrame(rafId.current) }
}, [])
```

##### 시세 플래시 효과 (Bypass React)

```typescript
// 가격 변동 시 빨강/초록 깜빡임(Flash) 효과는 React 상태를 거치지 않음
// Zustand transient update 패턴 사용

const priceRef = useRef<HTMLSpanElement>(null)

useEffect(() => {
  const unsub = useRealtimeStore.subscribe(
    (state) => state.prices[symbol],
    (newPrice, prevPrice) => {
      if (!priceRef.current || !newPrice || !prevPrice) return
      // DOM 직접 조작 — React 리렌더링 없음
      priceRef.current.textContent = newPrice.toLocaleString('ko-KR')
      priceRef.current.classList.remove('flash-up', 'flash-down')
      priceRef.current.classList.add(newPrice > prevPrice ? 'flash-up' : 'flash-down')
      setTimeout(() => priceRef.current?.classList.remove('flash-up', 'flash-down'), 300)
    }
  )
  return unsub
}, [symbol])
```

##### WS 연결 유실 시 UI 처리

```
WS 상태: connected → UI 정상 표시
WS 상태: reconnecting → 모든 실시간 시세 영역에:
  1. 반투명 오버레이 (opacity: 0.5)
  2. "⚠ 실시간 데이터 연결 끊김 — 재연결 시도 중..." 배너
  3. 시세 데이터 옆에 🕐 stale 아이콘 표시
  4. 마지막 수신 시간 표시 ("5초 전 데이터")
WS 상태: disconnected (재연결 실패) → 시세 영역 전체 Gray-out + "연결 실패" 오류
```

---

### 18.3 트레이딩 도메인 유효성 검증

#### 호가 단위 (Tick Size) 룰셋

**현재 구현됨** (`OrderEntryForm.tsx`의 `getTickSize` 함수):

| 가격대 (KRW) | 호가 단위 | 시장 |
|-------------|----------|------|
| < 1,000 | 1원 | KOSPI/KOSDAQ 공통 |
| 1,000 ~ 5,000 | 5원 | KOSPI/KOSDAQ 공통 |
| 5,000 ~ 10,000 | 10원 | KOSPI/KOSDAQ 공통 |
| 10,000 ~ 50,000 | 50원 | KOSPI/KOSDAQ 공통 |
| 50,000 ~ 100,000 | 100원 | KOSPI/KOSDAQ 공통 |
| 100,000 ~ 500,000 | 500원 | KOSPI/KOSDAQ 공통 |
| ≥ 500,000 | 1,000원 | KOSPI/KOSDAQ 공통 |

**UI 적용:**
- `<input step={getTickSize(currentPrice)}>` — 동적 step 속성
- ▲▼ 버튼: `roundToTickSize(price ± tickSize)` — 호가 단위로 증감
- `onBlur`: 입력값을 가장 가까운 호가 단위로 자동 보정
- 하단 안내: `"호가 단위: ₩{tickSize}"` 표시

**해외 주식:**
- KIS 해외주식 API 사용 시 거래소별 tick size 적용 (NYSE/NASDAQ: $0.01, 기타: 거래소별 상이)
- `OverseasTradingPanel`에서 거래소 코드 기반 동적 적용

#### VI (변동성 완화장치) 상태 UI

> **현재 미구현 — 향후 구현 대상**

KIS API의 VI 발동/해제 정보를 활용한 UI 처리 규칙:

```
VI 발동 시:
  1. Terminal SmartChart에 VI 발동 구간 시각적 표시 (배경 색상 변경)
  2. OrderEntryForm에 경고 배너: "⚠ 변동성 완화장치(VI) 발동 중 — 단일가 매매"
  3. 주문 유형을 자동으로 '지정가'로 전환 (시장가 비활성화)
  4. Market 페이지에 VI 발동 종목 필터 탭 추가

VI 해제 시:
  1. 경고 배너 자동 제거
  2. 주문 유형 제한 해제
  3. toast: "삼성전자(005930) VI 해제됨"

구현 Hook (신규 필요):
  useKisViStatus(symbol) → GET /api/v1/kis/domestic/vi-status/{symbol}
  WebSocket 채널: 'vi_event' → { symbol, status: 'triggered'|'released', timestamp }
```

#### 증거금률/위탁증거금 검증

```
주문 제출 전 프론트엔드 사전 검증:
  1. 예수금(가용현금) ≥ 주문금액 * 증거금률 확인
  2. 증거금률: 보통주 40%, 신용 30%, ETF 100% 등 (종목별 상이)
  3. 검증 실패 시: OrderEntryForm에 인라인 에러 "증거금 부족: 필요 ₩X / 보유 ₩Y"
  4. 참고: 백엔드에서도 최종 검증하므로 프론트엔드는 UX 가이드 목적
```

---

### 18.4 낙관적 업데이트 (Optimistic Updates) 정책

> **현재 미구현** — 모든 mutation이 서버 응답 후 UI 갱신. 향후 UX 개선 시 적용

#### 필수 적용 대상

| Mutation | Optimistic 동작 | Rollback |
|----------|-----------------|---------|
| `useAddToWatchlist(symbol)` | 캐시에 즉시 종목 추가 + UI 반영 | API 실패 시 캐시 원복 + toast("추가 실패") |
| `useRemoveFromWatchlist(symbol)` | 캐시에서 즉시 제거 + UI 반영 | API 실패 시 캐시 원복 |
| `useTogglePinNote(id)` | 핀 상태 즉시 토글 + 카드 순서 변경 | 실패 시 원복 |
| `useMarkAllRead()` | 모든 알림 즉시 읽음 처리 + 배지 카운트 0 | 실패 시 원복 |

#### 권장 적용 대상 (UX 향상)

| Mutation | Optimistic 동작 | 비고 |
|----------|-----------------|------|
| `usePlaceOrder()` | 미체결 테이블에 "접수 중..." 임시 Row 삽입 | WS orderEvent로 실제 상태 수신 시 교체 |
| `useCancelOrder(id)` | 해당 주문 Row에 "취소 중..." 스타일 적용 | API 응답 후 완전 제거 또는 원복 |
| `useUpdatePreferences()` | 토글 즉시 반영 | 설정 변경은 실패가 드물지만 롤백 준비 |

#### 구현 패턴 (React Query onMutate/onError/onSettled)

```typescript
// 예시: useAddToWatchlist
export function useAddToWatchlist() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (symbol: string) => tradingApi.addToWatchlist(symbol),
    onMutate: async (symbol) => {
      // 1. 진행 중인 refetch 취소 (경합 방지)
      await queryClient.cancelQueries({ queryKey: ['watchlist'] })
      // 2. 현재 캐시 스냅샷 저장
      const previous = queryClient.getQueryData(['watchlist'])
      // 3. 캐시에 낙관적 업데이트
      queryClient.setQueryData(['watchlist'], (old) => [...(old || []), { symbol, added_at: new Date() }])
      return { previous }
    },
    onError: (_err, _symbol, context) => {
      // 4. 실패 시 스냅샷으로 롤백
      queryClient.setQueryData(['watchlist'], context?.previous)
      toast.error('관심종목 추가 실패')
    },
    onSettled: () => {
      // 5. 성공/실패 관계없이 서버 데이터로 동기화
      queryClient.invalidateQueries({ queryKey: ['watchlist'] })
    },
  })
}
```

---

### 18.5 무거운 연산의 Web Worker 격리

> **현재 미구현** — 모든 연산이 메인 스레드에서 실행. 향후 성능 최적화 시 적용

#### Worker 격리 대상

| 연산 | 위치 | 예상 복잡도 | Worker 사용 시 효과 |
|------|------|-----------|-------------------|
| 백테스트 결과 파싱 | Strategy Backtest 탭 | O(n) — 수만 건 캔들 데이터 | 메인 스레드 블로킹 방지 → 호가창 업데이트 유지 |
| 상관관계 매트릭스 | Portfolio Correlation | O(n²) — 종목 수 × 기간 | 대규모 포트폴리오 시 UI 프리징 방지 |
| 기술 지표 계산 | Terminal Chart overlay | O(n) — RSI, MACD, Bollinger 등 | 차트 오버레이 계산 시 부드러운 렌더링 유지 |
| 대규모 테이블 정렬/필터 | Market 랭킹, 주문내역 | O(n log n) — 1,000+ 행 | 정렬 중 UI 반응성 유지 |
| PnL 히트맵 연산 | Reports PnL Calendar | O(365 × trades/day) | 연간 데이터 가공 |

#### 구현 패턴

```typescript
// Next.js Web Worker 패턴
// workers/backtest-worker.ts
self.addEventListener('message', (e: MessageEvent) => {
  const { candles, strategy } = e.data
  const result = runBacktestCalculation(candles, strategy) // CPU 집약 연산
  self.postMessage({ type: 'result', data: result })
})

// 컴포넌트에서 사용
const workerRef = useRef<Worker | null>(null)

useEffect(() => {
  workerRef.current = new Worker(
    new URL('@/workers/backtest-worker.ts', import.meta.url)
  )
  workerRef.current.onmessage = (e) => {
    if (e.data.type === 'result') setResult(e.data.data)
    setIsComputing(false)
  }
  return () => workerRef.current?.terminate()
}, [])

// 연산 트리거
const compute = useCallback((data) => {
  setIsComputing(true)
  workerRef.current?.postMessage(data)
}, [])
```

**구현 우선순위:**
1. 🔴 **즉시** — 백테스트 결과 파싱 (데이터 규모가 가장 큼)
2. 🟡 **중기** — 상관관계 매트릭스, 기술 지표 계산
3. 🟢 **향후** — 테이블 정렬, PnL 연산 (성능 이슈 발생 시)

---

### 18.6 수치 정밀도 및 부동소수점 에러 대응

> **현재 미구현** — 네이티브 `number` 타입만 사용. `Decimal.js` 미설치.

#### 문제점

```javascript
// JavaScript 부동소수점 이슈
0.1 + 0.2                     // → 0.30000000000000004
72000 * 10 * 0.00015          // → 108.00000000000001 (수수료 계산 오류)
(100000 - 99850) / 99850      // → 0.0015022533800700351 (수익률 0.150225...% 반올림 필요)
```

#### 정밀도 정책

| 영역 | 연산 방식 | 표시 방식 | 비고 |
|------|----------|----------|------|
| **주문 금액** (수량 × 단가) | `Decimal.js` 필수 | `Intl.NumberFormat('ko-KR')` | 정수 KRW, 소수점 없음 |
| **수수료 계산** | `Decimal.js` 필수 | `formatCurrency()` | 0.015% 등 소수점 비율 연산 |
| **수익률 (%)** | `Decimal.js` 필수 | `formatPercent(value, 2)` | 소수점 2자리 반올림 |
| **해외 주식 가격** | `Decimal.js` 필수 | `Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' })` | 소수점 2자리 |
| **환율 계산** | `Decimal.js` 필수 | 소수점 2자리 | KRW ↔ USD 변환 |
| **단순 표시 (서버값 그대로)** | 네이티브 `number` 허용 | `toLocaleString('ko-KR')` | 서버에서 이미 정밀 계산된 값은 그대로 표시 가능 |

#### 구현 계획

```bash
# 1. 의존성 추가
npm install decimal.js
```

```typescript
// 2. lib/decimal.ts — 유틸리티 래퍼
import Decimal from 'decimal.js'

/** 주문 금액 계산 (정밀) */
export function calcOrderAmount(price: number, quantity: number): number {
  return new Decimal(price).mul(quantity).toNumber()
}

/** 수수료 계산 (정밀) */
export function calcFee(amount: number, feeRate: number): number {
  return new Decimal(amount).mul(feeRate).toDecimalPlaces(0, Decimal.ROUND_CEIL).toNumber()
}

/** 수익률 계산 (정밀) */
export function calcReturnRate(current: number, base: number): number {
  if (base === 0) return 0
  return new Decimal(current).minus(base).div(base).mul(100).toDecimalPlaces(2).toNumber()
}

/** 해외 주식 가격 (소수점 2자리 보존) */
export function formatUSD(value: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(value)
}
```

```typescript
// 3. 금지 패턴 (ESLint 규칙 추가 권장)
// ❌ price * quantity * 0.00015     ← 네이티브 곱셈 금지
// ✅ calcFee(calcOrderAmount(price, quantity), 0.00015)

// ❌ ((current - base) / base * 100).toFixed(2)  ← 정밀도 유실
// ✅ calcReturnRate(current, base)
```

#### 표시 포맷 통합 규칙

| 데이터 유형 | 포맷 함수 | 예시 |
|-----------|----------|------|
| KRW 금액 | `formatCurrency(value)` | ₩72,000 |
| KRW 금액 (축약) | `formatCurrency(value, { compact: true })` | ₩7.2만 |
| USD 금액 | `formatUSD(value)` | $150.25 |
| 퍼센트 | `formatPercent(value, 2)` | +3.52% |
| 수량 | `formatNumber(value)` | 1,500 |
| 거래량 | `formatNumber(value)` (축약 시 `Intl compact`) | 1,234,567 또는 1.2M |

---

### 18.7 에러 격리 및 복구 전략 (Error Boundary 계층)

#### Error Boundary 계층 구조

```
<html>
  <body>
    ┌─ GlobalErrorBoundary (app/global-error.tsx) ──────────────┐
    │  최후방 – Provider 레벨 에러 캐치                           │
    │  ┌─ ErrorBoundary (app/error.tsx) ──────────────────────┐  │
    │  │  페이지 레벨 에러 캐치                                │  │
    │  │  ┌─ ComponentErrorBoundary ────────────────────────┐ │  │
    │  │  │  개별 위젯/패널 레벨 에러 캐치                    │ │  │
    │  │  │  에러 발생 시: 해당 패널만 에러 카드 표시          │ │  │
    │  │  │  나머지 페이지는 정상 동작 유지                   │ │  │
    │  │  └────────────────────────────────────────────────┘ │  │
    │  └──────────────────────────────────────────────────────┘  │
    └────────────────────────────────────────────────────────────┘
```

#### 격리 범위

| Boundary | 영향 범위 | 복구 방법 | 표시 |
|----------|----------|----------|------|
| Global | 전체 앱 크래시 | 페이지 새로고침 | 전체 화면 에러 |
| Page | 현재 페이지 | `reset()` 호출 또는 대시보드 이동 | 에러 카드 + 재시도 |
| Component | 개별 위젯 | 위젯 재마운트 | 해당 패널만 에러 + 재시도 버튼 |

**원칙:**
- Terminal, Dashboard 등 다중 패널 페이지는 각 패널을 `ComponentErrorBoundary`로 감싸야 함
- 하나의 패널 에러가 전체 페이지를 먹지 않도록 격리
- 에러 로깅: 프로덕션에서는 에러 리포팅 서비스로 전송 (향후 Sentry/DataDog 연동)
