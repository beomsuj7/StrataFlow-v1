# Copilot Instructions — KIS Trading Platform

## 필수 참조 문서
- `docs/DevelopingRule.md` — 프로젝트 불변 규칙
- `docs/ULTIMATE_PROJECT_GOAL.md` — 아키텍처/비전

## Frontend 핵심 규칙

### 종목명 표시 (FE-06, 최우선)
- **종목코드(`symbol`)를 사용자에게 직접 표시하지 않는다.**
- 항상 `formatStockLabel(name, symbol)` 사용 → `"삼성전자(005930)"` 형식
- 종목명이 없을 경우 `useStockNames(symbols)` 훅으로 resolve
- 테이블 헤더, aria-label, tooltip, 에러 메시지 모두 동일 적용
- `{symbol}`, `{item.symbol}`, `{stock.symbol}` 직접 렌더링 = Anti-Pattern

```tsx
// ✅ CORRECT
import { formatStockLabel } from '@/lib/utils';
import { useStockNames } from '@/lib/hooks/use-queries';
const { data: nameMap } = useStockNames(symbols);
<span>{formatStockLabel(nameMap?.[symbol], symbol)}</span>

// ❌ WRONG
<span>{symbol}</span>
<span>{position.symbol}</span>
```

### API 호출 규칙
- 컴포넌트/페이지에서 `@/lib/api/*` 직접 import 금지
- `@/lib/hooks/use-queries` 훅만 사용
- 새 API 연동 시 `query-keys.ts` → 도메인 훅 → barrel re-export 순서

### 탭 구조 (2-Tier Mega-Tab)
- 모든 주요 페이지는 mega-tab 그룹 + 서브탭 2계층 구조
- 새 탭 추가 시 기존 mega-tab 그룹에 서브탭으로 추가
- 단독 flat 탭 추가 금지

### 연결 상태 표시
- WebSocket 상태: `connection-store`의 `useServiceStatus('websocket')` 사용
- `useStockPriceStream().isConnected` 등 로컬 상태를 UI에 직접 표시 금지

### 금액 처리
- `float` 금지 → `Decimal` (백엔드), JS에서는 정수 원 단위 처리
- 화면 표시: `toLocaleString('ko-KR')` 포맷

### Import 순서
1. React/Next.js 내장
2. 서드파티 (zustand, react-query, lucide)
3. `@/lib/`, `@/stores/`, `@/types/`
4. `@/components/`
5. 로컬 상대 경로

### 코드 변경 시 문서 갱신 필수
- `FRONTEND_FUNCTION_LIST.md` — 컴포넌트/탭/훅 변경 시
- `API_FUNCTION_LIST.md` — API 엔드포인트 변경 시
- 문서 미갱신 = 리뷰 거부 (DevelopingRule §11)
