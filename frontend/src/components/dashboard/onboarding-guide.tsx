'use client'

import { useState } from 'react'
import Link from 'next/link'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import {
  Wallet,
  TrendingUp,
  Bot,
  Newspaper,
  CheckCircle2,
  ChevronRight,
  X,
  Sparkles,
} from 'lucide-react'

interface OnboardingStep {
  id: string
  title: string
  description: string
  icon: React.ReactNode
  href: string
  cta: string
  completed: boolean
}

interface OnboardingGuideProps {
  hasBalance: boolean
  hasPositions: boolean
  hasStrategies: boolean
  hasOrders: boolean
  className?: string
}

const DISMISSED_KEY = 'dashboard-onboarding-dismissed'

export function OnboardingGuide({
  hasBalance,
  hasPositions,
  hasStrategies,
  hasOrders,
  className,
}: OnboardingGuideProps) {
  const [dismissed, setDismissed] = useState(() => {
    if (typeof window === 'undefined') return false
    return localStorage.getItem(DISMISSED_KEY) === 'true'
  })

  if (dismissed) return null

  const steps: OnboardingStep[] = [
    {
      id: 'balance',
      title: '계좌 연동',
      description: '거래를 시작하려면 계좌를 설정하세요',
      icon: <Wallet className="h-5 w-5" />,
      href: '/settings',
      cta: '설정하기',
      completed: hasBalance,
    },
    {
      id: 'trade',
      title: '첫 거래',
      description: '터미널에서 매수/매도를 실행하세요',
      icon: <TrendingUp className="h-5 w-5" />,
      href: '/terminal',
      cta: '거래하기',
      completed: hasOrders,
    },
    {
      id: 'strategy',
      title: '전략 생성',
      description: '자동매매 전략을 설정해 보세요',
      icon: <Bot className="h-5 w-5" />,
      href: '/strategy/new',
      cta: '만들기',
      completed: hasStrategies,
    },
    {
      id: 'market',
      title: '시장 분석',
      description: '뉴스와 시장 데이터를 확인하세요',
      icon: <Newspaper className="h-5 w-5" />,
      href: '/market',
      cta: '보기',
      completed: hasPositions, // proxy: if they have positions, they've likely explored
    },
  ]

  const completedCount = steps.filter(s => s.completed).length
  const allDone = completedCount === steps.length

  if (allDone) return null

  const progress = (completedCount / steps.length) * 100

  const handleDismiss = () => {
    localStorage.setItem(DISMISSED_KEY, 'true')
    setDismissed(true)
  }

  return (
    <div className={cn('rounded-lg border bg-gradient-to-r from-primary/5 to-primary/10 p-4 sm:p-6', className)}>
      <div className="flex items-start justify-between mb-4">
        <div className="flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-primary" />
          <div>
            <h3 className="font-semibold">시작하기</h3>
            <p className="text-xs text-muted-foreground">{completedCount}/{steps.length} 완료</p>
          </div>
        </div>
        <button
          onClick={handleDismiss}
          className="text-muted-foreground hover:text-foreground transition-colors p-1"
          aria-label="온보딩 가이드 닫기"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Progress bar */}
      <div className="h-1.5 bg-muted rounded-full overflow-hidden mb-4">
        <div
          className="h-full bg-primary rounded-full transition-all duration-500"
          style={{ width: `${progress}%` }}
        />
      </div>

      {/* Steps */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((step, i) => (
          <div
            key={step.id}
            className={cn(
              'rounded-lg border p-3 transition-colors',
              step.completed
                ? 'bg-green-50 dark:bg-green-950/30 border-green-200 dark:border-green-800'
                : 'bg-card hover:bg-muted/50'
            )}
          >
            <div className="flex items-center gap-2 mb-2">
              {step.completed ? (
                <CheckCircle2 className="h-5 w-5 text-green-500 shrink-0" />
              ) : (
                <div className="h-5 w-5 rounded-full border-2 border-muted-foreground/30 flex items-center justify-center text-xs text-muted-foreground shrink-0">
                  {i + 1}
                </div>
              )}
              <span className={cn('text-sm font-medium', step.completed && 'line-through text-muted-foreground')}>
                {step.title}
              </span>
            </div>
            <p className="text-xs text-muted-foreground mb-3">{step.description}</p>
            {!step.completed && (
              <Link href={step.href}>
                <Button size="sm" variant="outline" className="w-full h-7 text-xs">
                  {step.cta}
                  <ChevronRight className="h-3 w-3 ml-1" />
                </Button>
              </Link>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
