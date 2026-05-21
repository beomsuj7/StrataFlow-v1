'use client'

import { useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { AlertTriangle, RotateCcw } from 'lucide-react'

export default function StrategyError({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => {
    if (process.env.NODE_ENV !== 'production') console.error('[Strategy Error]', error)
  }, [error])

  return (
    <div className="flex min-h-[40vh] flex-col items-center justify-center space-y-4 text-center px-4">
      <div className="rounded-full bg-destructive/10 p-3">
        <AlertTriangle className="h-8 w-8 text-destructive" />
      </div>
      <div className="space-y-1">
        <h3 className="text-lg font-semibold">전략 관리 오류</h3>
        <p className="text-sm text-muted-foreground max-w-sm">전략 데이터를 불러오는 중 오류가 발생했습니다. 실행 중인 전략은 영향받지 않습니다.</p>
      </div>
      <Button onClick={reset} size="sm" className="gap-2">
        <RotateCcw className="h-4 w-4" />
        다시 시도
      </Button>
    </div>
  )
}
