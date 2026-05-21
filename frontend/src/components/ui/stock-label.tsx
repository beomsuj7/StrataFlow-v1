'use client'

import { useStockNames } from '@/lib/hooks/use-stock-queries'
import { formatStockLabel } from '@/lib/utils'

interface StockLabelProps {
  /** 종목코드 (예: '005930') */
  symbol: string
  /** 이미 resolve된 종목명이 있으면 API 호출을 건너뜀 */
  name?: string | null
  /** 추가 className */
  className?: string
  /** true면 코드만 작게 표시 (이름 아래) */
  showCode?: boolean
}

/**
 * 종목코드를 자동으로 "종목명(코드)" 형식으로 표시하는 컴포넌트.
 *
 * 종목코드만 직접 렌더링(`{symbol}`)하지 말고 이 컴포넌트를 사용하세요.
 *
 * @example
 * // 자동 이름 조회
 * <StockLabel symbol="005930" />
 *
 * // 이미 이름이 있는 경우 (API 호출 안 함)
 * <StockLabel symbol="005930" name="삼성전자" />
 *
 * // 이름 + 코드 2줄 표시
 * <StockLabel symbol="005930" showCode />
 */
export function StockLabel({ symbol, name, className, showCode }: StockLabelProps) {
  const shouldFetch = !name && !!symbol
  const { data: stockNames } = useStockNames(
    shouldFetch ? [symbol] : [],
    { staleTime: 10 * 60 * 1000 },
  )

  const resolvedName = name || stockNames?.[symbol]

  if (showCode) {
    return (
      <span className={className}>
        <span className="font-medium">{resolvedName || symbol}</span>
        {resolvedName && resolvedName !== symbol && (
          <span className="block text-xs text-muted-foreground font-mono">{symbol}</span>
        )}
      </span>
    )
  }

  return (
    <span className={className}>
      {formatStockLabel(resolvedName, symbol)}
    </span>
  )
}
