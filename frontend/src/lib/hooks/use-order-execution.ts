/**
 * useOrderExecution — 주문 실행 공통 로직
 *
 * OrderEntryForm, OneClickTradingPanel, QuickOrderBar 3개 컴포넌트의
 * 중복 주문 제출/검증/토스트 로직을 하나로 통합합니다.
 */
import { useCallback, useRef } from 'react'
import { usePlaceOrder, useValidateOrder, useStockNames } from '@/lib/hooks/use-queries'
import { formatStockLabel } from '@/lib/utils'
import toast from 'react-hot-toast'
import type { OrderCreateRequest, OrderSide } from '@/types/api-types'

export interface OrderExecutionOptions {
  /** 주문 전 서버 사전 검증 수행 여부 (기본: false) */
  preValidate?: boolean
  /** 검증 타임아웃(ms). preValidate 활성 시 적용 (기본: 3000) */
  validateTimeout?: number
  /** 성공 시 사운드 재생 콜백 */
  onSound?: (type: 'success' | 'error') => void
  /** 주문 성공 시 콜백 */
  onSuccess?: () => void
  /** 주문 실패 시 콜백 */
  onError?: (error: Error) => void
}

export interface OrderExecutionResult {
  /** 주문 실행 함수. 검증→제출→토스트까지 일괄 처리 */
  execute: (order: OrderCreateRequest) => Promise<boolean>
  /** 현재 제출 중 여부 */
  isSubmitting: boolean
  /** 종목 표시 문자열 생성 (종목명(코드) 형식) */
  formatSymbol: (symbol: string) => string
  /** 하위 mutation isPending */
  isPending: boolean
}

export function useOrderExecution(
  symbols: string[],
  options: OrderExecutionOptions = {},
): OrderExecutionResult {
  const {
    preValidate = false,
    validateTimeout = 3000,
    onSound,
    onSuccess,
    onError,
  } = options

  const placeOrderMutation = usePlaceOrder()
  const validateOrderMutation = useValidateOrder()
  const { data: stockNameMap } = useStockNames(symbols)
  const isSubmittingRef = useRef(false)

  const formatSymbol = useCallback(
    (symbol: string) => formatStockLabel(stockNameMap?.[symbol], symbol),
    [stockNameMap],
  )

  const execute = useCallback(
    async (order: OrderCreateRequest): Promise<boolean> => {
      if (isSubmittingRef.current) return false
      isSubmittingRef.current = true

      const sideLabel = order.side === 'BUY' ? '매수' : '매도'
      const symbolLabel = formatSymbol(order.symbol)
      const orderDesc = `${sideLabel} ${symbolLabel} × ${order.quantity}주`

      try {
        // 서버 사전 검증 (선택)
        if (preValidate) {
          try {
            const validation = await Promise.race([
              validateOrderMutation.mutateAsync({
                symbol: order.symbol,
                side: order.side as OrderSide,
                quantity: order.quantity,
                price: order.price ?? undefined,
                order_type: order.order_type,
              }),
              new Promise<never>((_, reject) => {
                const signal = AbortSignal.timeout(validateTimeout)
                signal.addEventListener('abort', () => reject(new Error('timeout')))
              }),
            ])
            if (validation && !validation.is_valid && validation.errors?.length) {
              validation.errors.forEach((err: string) => toast.error(err, { duration: 4000 }))
              return false
            }
          } catch {
            // 검증 엔드포인트 불가 시 주문은 계속 진행 (graceful degradation)
          }
        }

        // 주문 제출
        await placeOrderMutation.mutateAsync(order)

        toast.success(`주문 접수 완료: ${orderDesc}`, { icon: '✓', duration: 4000 })
        onSound?.('success')
        onSuccess?.()
        return true
      } catch (error: unknown) {
        const err = error instanceof Error ? error : new Error('알 수 없는 오류')
        toast.error(`주문 실패: ${err.message}`, { icon: '✕', duration: 5000 })
        onSound?.('error')
        onError?.(err)
        return false
      } finally {
        isSubmittingRef.current = false
      }
    },
    [formatSymbol, preValidate, validateTimeout, placeOrderMutation, validateOrderMutation, onSound, onSuccess, onError],
  )

  return {
    execute,
    isSubmitting: placeOrderMutation.isPending,
    formatSymbol,
    isPending: placeOrderMutation.isPending,
  }
}
