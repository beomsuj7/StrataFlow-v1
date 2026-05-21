'use client'

import Link from 'next/link'
import { Button } from '@/components/ui/button'
import { 
  Plus, 
  Briefcase, 
  Bot, 
  Settings, 
  TrendingUp,
  FileText
} from 'lucide-react'
import { cn } from '@/lib/utils'

interface QuickAction {
  label: string
  icon: React.ReactNode
  href: string
  variant?: 'default' | 'secondary' | 'outline'
  description?: string
}

const quickActions: QuickAction[] = [
  {
    label: '새 주문',
    icon: <Plus className="h-5 w-5" />,
    href: '/terminal?action=new-order',
    variant: 'default',
    description: '새 거래 주문',
  },
  {
    label: '포지션',
    icon: <Briefcase className="h-5 w-5" />,
    href: '/terminal',
    variant: 'outline',
    description: '보유 포지션 보기',
  },
  {
    label: '봇 시작',
    icon: <Bot className="h-5 w-5" />,
    href: '/strategy',
    variant: 'outline',
    description: '전략 관리',
  },
  {
    label: '보고서',
    icon: <FileText className="h-5 w-5" />,
    href: '/portfolio',
    variant: 'outline',
    description: '성과 보고서',
  },
]

interface QuickActionsProps {
  className?: string
}

export function QuickActions({ className }: QuickActionsProps) {
  return (
    <div data-testid="quick-actions" className={cn('rounded-lg border bg-card p-6', className)}>
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-lg font-semibold">빠른 실행</h3>
        <TrendingUp className="h-5 w-5 text-muted-foreground" />
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {quickActions.map((action) => (
          <Link key={action.label} href={action.href}>
            <Button
              variant={action.variant}
              className="w-full h-auto flex-col items-center justify-center py-4 space-y-2 hover:shadow-md active:scale-95 transition-all"
            >
              {action.icon}
              <span className="text-sm font-medium">{action.label}</span>
              {action.description && (
                <span className="text-xs text-muted-foreground">{action.description}</span>
              )}
            </Button>
          </Link>
        ))}
      </div>

      <div className="mt-4 pt-4 border-t">
        <Link href="/settings">
          <Button variant="ghost" className="w-full justify-start">
            <Settings className="h-4 w-4 mr-2" />
            설정 및 환경설정
          </Button>
        </Link>
      </div>
    </div>
  )
}
