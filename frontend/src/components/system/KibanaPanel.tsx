'use client'

/**
 * KibanaPanel — Embeds Kibana dashboards via iframe or provides deep-links.
 * Placed under Settings → 연동 → Kibana 대시보드
 */

import { useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { ExternalLink, BarChart3, Activity, AlertTriangle, Maximize2, Minimize2 } from 'lucide-react'

const KIBANA_BASE = process.env.NEXT_PUBLIC_KIBANA_URL || 'http://localhost:15601'

const DASHBOARDS = [
  {
    id: 'system-health',
    title: '시스템 헬스',
    description: 'CPU, 메모리, 디스크, 응답시간 모니터링',
    icon: Activity,
    path: '/app/dashboards#/view/system-health',
  },
  {
    id: 'trading-overview',
    title: '트레이딩 개요',
    description: '주문 체결, 수익률, 포지션 현황',
    icon: BarChart3,
    path: '/app/dashboards#/view/trading-overview',
  },
  {
    id: 'ml-anomalies',
    title: 'ML 이상 탐지',
    description: '에러율 스파이크, 레이턴시 이상 탐지 결과',
    icon: AlertTriangle,
    path: '/app/ml/jobs',
  },
] as const

export default function KibanaPanel() {
  const [activeFrame, setActiveFrame] = useState<string | null>(null)
  const [expanded, setExpanded] = useState(false)

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="py-3 px-4">
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="text-sm">Kibana 대시보드</CardTitle>
              <CardDescription className="text-xs mt-0.5">
                ELK 스택 시각화 (Elasticsearch → Kibana)
              </CardDescription>
            </div>
            <Badge variant="outline" className="text-[10px]">
              {KIBANA_BASE}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="px-4 pb-4">
          <div className="grid gap-3 sm:grid-cols-3">
            {DASHBOARDS.map((dash) => {
              const Icon = dash.icon
              const isActive = activeFrame === dash.id
              return (
                <Card
                  key={dash.id}
                  className={`cursor-pointer transition-colors hover:bg-accent/50 ${isActive ? 'ring-2 ring-primary' : ''}`}
                  onClick={() => setActiveFrame(isActive ? null : dash.id)}
                >
                  <CardContent className="p-3 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <Icon className="h-4 w-4 text-muted-foreground" />
                      <a
                        href={`${KIBANA_BASE}${dash.path}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="text-muted-foreground hover:text-primary"
                      >
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                    <h4 className="text-xs font-medium">{dash.title}</h4>
                    <p className="text-[10px] text-muted-foreground">{dash.description}</p>
                  </CardContent>
                </Card>
              )
            })}
          </div>
        </CardContent>
      </Card>

      {/* Embedded Kibana iframe */}
      {activeFrame && (
        <Card>
          <CardHeader className="py-2 px-4">
            <div className="flex items-center justify-between">
              <CardTitle className="text-xs">
                {DASHBOARDS.find((d) => d.id === activeFrame)?.title}
              </CardTitle>
              <div className="flex gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6"
                  onClick={() => setExpanded(!expanded)}
                >
                  {expanded ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
                </Button>
                <a
                  href={`${KIBANA_BASE}${DASHBOARDS.find((d) => d.id === activeFrame)?.path}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center justify-center h-6 w-6 rounded-md hover:bg-accent"
                >
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <iframe
              src={`${KIBANA_BASE}${DASHBOARDS.find((d) => d.id === activeFrame)?.path}?embed=true`}
              className={`w-full border-0 rounded-b-lg ${expanded ? 'h-[80vh]' : 'h-[400px]'}`}
              title={DASHBOARDS.find((d) => d.id === activeFrame)?.title}
              sandbox="allow-scripts allow-same-origin allow-popups"
            />
          </CardContent>
        </Card>
      )}
    </div>
  )
}
