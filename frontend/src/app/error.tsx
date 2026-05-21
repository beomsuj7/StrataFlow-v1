'use client'

import { useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { AlertTriangle, RotateCcw, Home } from 'lucide-react'
import Link from 'next/link'

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string }
  reset: () => void
}) {
  useEffect(() => {
    if (process.env.NODE_ENV !== 'production') console.error('[Page Error]', error)
  }, [error])

  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center space-y-6 text-center px-4">
      <div className="rounded-full bg-destructive/10 p-4">
        <AlertTriangle className="h-10 w-10 text-destructive" />
      </div>

      <div className="space-y-2">
        <h2 className="text-2xl font-bold tracking-tight">문제가 발생했습니다</h2>
        <p className="text-muted-foreground max-w-md">
          페이지를 불러오는 중 예기치 않은 오류가 발생했습니다. 다시 시도하거나 대시보드로 돌아가세요.
        </p>
        {error.digest && (
          <p className="text-xs text-muted-foreground font-mono mt-2">
            오류 ID: {error.digest}
          </p>
        )}
      </div>

      <div className="flex items-center gap-3">
        <Button onClick={reset} variant="default" className="gap-2">
          <RotateCcw className="h-4 w-4" />
          다시 시도
        </Button>
        <Link
          href="/dashboard"
          className="inline-flex items-center justify-center gap-2 rounded-md border border-input bg-background px-4 py-2 text-sm font-medium ring-offset-background transition-colors hover:bg-accent hover:text-accent-foreground"
        >
          <Home className="h-4 w-4" />
          대시보드로 돌아가기
        </Link>
      </div>
    </div>
  )
}
