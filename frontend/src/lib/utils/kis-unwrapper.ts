/**
 * KIS API 응답 언래핑 유틸리티
 *
 * KIS API는 엔드포인트마다 응답 형식이 다릅니다:
 *   1. Array<Record>          → [0] 사용
 *   2. { summary: [...] }     → summary[0] 사용
 *   3. { output2: {...} }     → output2 사용
 *   4. { output1: [...] }     → output1[0] 사용
 *   5. 평탄 객체              → 직접 사용
 *   6. null / undefined       → null 반환
 *   7. 빈 배열                → null 반환
 *
 * PortfolioRiskEnhanced 등 여러 컴포넌트에서 공유합니다.
 */

const LOG_PREFIX = '[KIS-Unwrap]'

/**
 * KIS API 원시 응답에서 단일 레코드를 추출합니다.
 *
 * @param raw - KIS API 원시 응답
 * @param context - 로깅용 호출 컨텍스트 (예: 'balance', 'credit')
 * @returns 파싱된 레코드 또는 null
 */
export function unwrapKisData(
  raw: unknown,
  context?: string,
): Record<string, unknown> | null {
  if (!raw) {
    if (context && process.env.NODE_ENV !== 'production') {
      console.warn(`${LOG_PREFIX} [${context}] 응답 데이터가 없습니다 (null/undefined)`)
    }
    return null
  }

  // 1. 배열 → 첫 번째 요소
  if (Array.isArray(raw)) {
    if (raw.length === 0) {
      if (context && process.env.NODE_ENV !== 'production') {
        console.warn(`${LOG_PREFIX} [${context}] 빈 배열 응답`)
      }
      return null
    }
    return raw[0] as Record<string, unknown>
  }

  const obj = raw as Record<string, unknown>

  // 2. { summary: [...] }
  if (Array.isArray(obj.summary) && obj.summary.length > 0) {
    return obj.summary[0] as Record<string, unknown>
  }

  // 3. { output2: {...} } (단일 집계 행)
  if (obj.output2 && typeof obj.output2 === 'object' && !Array.isArray(obj.output2)) {
    return obj.output2 as Record<string, unknown>
  }

  // 4. { output1: [...] }
  if (Array.isArray(obj.output1) && obj.output1.length > 0) {
    return obj.output1[0] as Record<string, unknown>
  }

  // 5. 원시값(primitive)이 있는 평탄 객체
  const primitiveEntries = Object.entries(obj).filter(
    ([, v]) => v !== null && v !== undefined && typeof v !== 'object',
  )
  if (primitiveEntries.length > 0) {
    return obj
  }

  // 파싱 실패 — 로깅
  if (process.env.NODE_ENV !== 'production') {
    console.warn(
      `${LOG_PREFIX} [${context ?? 'unknown'}] 알 수 없는 응답 형식. 키: ${Object.keys(obj).join(', ')}`,
      raw,
    )
  }
  return null
}

/**
 * KIS API output1 배열에서 종목코드 목록을 추출합니다.
 */
export function extractKisSymbols(balance: unknown): Set<string> {
  if (!balance) return new Set<string>()
  const output = Array.isArray(balance)
    ? balance
    : (balance as Record<string, unknown>)?.output1
      ? (balance as Record<string, unknown[]>).output1
      : []
  return new Set(
    (output as Record<string, string>[])
      .map((h) => h.pdno || h.stck_shrn_iscd || '')
      .filter(Boolean),
  )
}
