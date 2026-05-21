'use client';

import { useState } from 'react';
import { useFinancials, useDisclosures, useCorporateActions, useEarningsSummary } from '@/lib/hooks/use-queries';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

function formatBil(v: number | undefined | null): string {
  if (v == null) return '--'
  if (Math.abs(v) >= 1e12) return `${Number(v / 1e12).toFixed(1)}조`
  if (Math.abs(v) >= 1e8) return `${Number(v / 1e8).toFixed(1)}억`
  if (Math.abs(v) >= 1e4) return `${Number(v / 1e4).toFixed(1)}만`
  return v.toLocaleString('ko-KR')
}

interface FundamentalsPanelProps {
  readonly symbol: string;
}

export function FundamentalsPanel({ symbol }: FundamentalsPanelProps) {
  const [subTab, setSubTab] = useState<'financials' | 'disclosures' | 'actions' | 'earnings'>('financials')

  const { data: financials, isLoading: finLoading } = useFinancials(symbol, 'QUARTERLY', 8)

  const { data: disclosures, isLoading: disLoading } = useDisclosures(symbol, 30, {
    enabled: !!symbol && subTab === 'disclosures',
  })

  const { data: corporateActions, isLoading: caLoading } = useCorporateActions(symbol, {
    enabled: !!symbol && subTab === 'actions',
  })

  const currentYear = new Date().getFullYear()
  const currentQuarter = Math.ceil((new Date().getMonth() + 1) / 3)

  const { data: earningsSummary, isLoading: esLoading } = useEarningsSummary(symbol, currentYear, currentQuarter, {
    enabled: !!symbol && subTab === 'earnings',
  })

  if (!symbol) return <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">종목을 선택하세요</div>

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-1">
        <Button size="sm" variant={subTab === 'financials' ? 'default' : 'outline'} className="h-6 text-[11px] px-2" onClick={() => setSubTab('financials')}>재무제표</Button>
        <Button size="sm" variant={subTab === 'disclosures' ? 'default' : 'outline'} className="h-6 text-[11px] px-2" onClick={() => setSubTab('disclosures')}>공시</Button>
        <Button size="sm" variant={subTab === 'actions' ? 'default' : 'outline'} className="h-6 text-[11px] px-2" onClick={() => setSubTab('actions')}>배당/분할</Button>
        <Button size="sm" variant={subTab === 'earnings' ? 'default' : 'outline'} className="h-6 text-[11px] px-2" onClick={() => setSubTab('earnings')}>AI 실적</Button>
      </div>

      {subTab === 'financials' && (
        finLoading ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground animate-pulse">재무 데이터 로딩 중...</div>
        ) : !financials?.length ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">재무 데이터 없음</div>
        ) : (
          <div className="overflow-x-auto">
            {/* Summary cards for latest quarter */}
            {(() => {
              const latest = financials[0]
              return (
                <div className="grid grid-cols-4 gap-2 mb-3">
                  <div className="rounded-lg border bg-card p-2 text-center">
                    <div className="text-[10px] text-muted-foreground">매출</div>
                    <div className="text-sm font-bold">{formatBil(latest.revenue)}</div>
                    {latest.revenue_growth_yoy != null && (
                      <div className={cn('text-[10px]', latest.revenue_growth_yoy >= 0 ? 'text-green-500' : 'text-red-500')}>
                        YoY {latest.revenue_growth_yoy >= 0 ? '+' : ''}{Number(latest.revenue_growth_yoy).toFixed(1)}%
                      </div>
                    )}
                  </div>
                  <div className="rounded-lg border bg-card p-2 text-center">
                    <div className="text-[10px] text-muted-foreground">영업이익</div>
                    <div className="text-sm font-bold">{formatBil(latest.operating_income)}</div>
                    {latest.operating_margin != null && (
                      <div className="text-[10px] text-muted-foreground">마진 {Number(latest.operating_margin).toFixed(1)}%</div>
                    )}
                  </div>
                  <div className="rounded-lg border bg-card p-2 text-center">
                    <div className="text-[10px] text-muted-foreground">순이익</div>
                    <div className="text-sm font-bold">{formatBil(latest.net_income)}</div>
                    {latest.net_profit_margin != null && (
                      <div className="text-[10px] text-muted-foreground">마진 {Number(latest.net_profit_margin).toFixed(1)}%</div>
                    )}
                  </div>
                  <div className="rounded-lg border bg-card p-2 text-center">
                    <div className="text-[10px] text-muted-foreground">EPS</div>
                    <div className="text-sm font-bold">{latest.eps != null ? `₩${latest.eps.toLocaleString('ko-KR')}` : '--'}</div>
                    {latest.eps_growth_yoy != null && (
                      <div className={cn('text-[10px]', latest.eps_growth_yoy >= 0 ? 'text-green-500' : 'text-red-500')}>
                        YoY {latest.eps_growth_yoy >= 0 ? '+' : ''}{Number(latest.eps_growth_yoy).toFixed(1)}%
                      </div>
                    )}
                  </div>
                </div>
              )
            })()}
            {/* Quarter-over-quarter table */}
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr className="text-muted-foreground">
                  <th className="text-left p-1">분기</th>
                  <th className="text-right p-1">매출</th>
                  <th className="text-right p-1">영업이익</th>
                  <th className="text-right p-1">순이익</th>
                  <th className="text-right p-1">ROE</th>
                  <th className="text-right p-1">부채비율</th>
                </tr>
              </thead>
              <tbody>
                {financials.map((f, i) => (
                  <tr key={i} className="border-b hover:bg-muted/50">
                    <td className="p-1 font-medium">{f.fiscal_year}Q{f.fiscal_quarter ?? '--'}</td>
                    <td className="p-1 text-right tabular-nums">{formatBil(f.revenue)}</td>
                    <td className="p-1 text-right tabular-nums">{formatBil(f.operating_income)}</td>
                    <td className="p-1 text-right tabular-nums">{formatBil(f.net_income)}</td>
                    <td className="p-1 text-right tabular-nums">{f.roe != null ? `${Number(f.roe).toFixed(1)}%` : '--'}</td>
                    <td className="p-1 text-right tabular-nums">{f.debt_to_equity_ratio != null ? `${Number(f.debt_to_equity_ratio).toFixed(0)}%` : '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}

      {subTab === 'disclosures' && (
        disLoading ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground animate-pulse">공시 로딩 중...</div>
        ) : !disclosures?.disclosures?.length ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">공시 내역 없음</div>
        ) : (
          <div className="space-y-1">
            {disclosures.disclosures.map((d) => (
              <a
                key={d.id}
                href={d.url || '#'}
                target="_blank"
                rel="noopener noreferrer"
                className="block p-2 rounded-md hover:bg-muted/50 transition-colors"
              >
                <p className="text-sm font-medium truncate">{d.title}</p>
                <div className="flex items-center gap-2 mt-0.5">
                  <span className="text-[10px] text-muted-foreground">{d.source || 'DART'}</span>
                  {d.published_at && <span className="text-[10px] text-muted-foreground">{new Date(d.published_at).toLocaleDateString('ko-KR')}</span>}
                </div>
              </a>
            ))}
          </div>
        )
      )}

      {subTab === 'actions' && (
        caLoading ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground animate-pulse">배당/분할 로딩 중...</div>
        ) : !corporateActions?.actions?.length ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">배당/분할 이력 없음</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-background border-b">
                <tr className="text-muted-foreground">
                  <th className="text-left p-1">일자</th>
                  <th className="text-left p-1">유형</th>
                  <th className="text-right p-1">내용</th>
                </tr>
              </thead>
              <tbody>
                {corporateActions.actions.map((a: any, i: number) => (
                  <tr key={i} className="border-b hover:bg-muted/50">
                    <td className="p-1">{a.date ? new Date(a.date).toLocaleDateString('ko-KR') : '--'}</td>
                    <td className="p-1">
                      <span className={cn(
                        'inline-block px-1.5 py-0.5 rounded text-[10px] font-medium',
                        a.type === 'dividend' ? 'bg-green-500/10 text-green-600' :
                        a.type === 'split' ? 'bg-blue-500/10 text-blue-600' :
                        'bg-orange-500/10 text-orange-600'
                      )}>
                        {a.type === 'dividend' ? '배당' : a.type === 'split' ? '액면분할' : a.type || '기타'}
                      </span>
                    </td>
                    <td className="p-1 text-right tabular-nums">{a.description || a.value || '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      )}

      {subTab === 'earnings' && (
        esLoading ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground animate-pulse">AI 실적분석 로딩 중...</div>
        ) : !earningsSummary ? (
          <div className="flex items-center justify-center h-20 text-sm text-muted-foreground">AI 실적 요약 없음</div>
        ) : (
          <div className="space-y-2">
            {earningsSummary.summary && (
              <p className="text-xs leading-relaxed whitespace-pre-wrap">{earningsSummary.summary}</p>
            )}
            {earningsSummary.highlights && earningsSummary.highlights.length > 0 && (
              <div className="space-y-1">
                <div className="text-[10px] font-medium text-muted-foreground">핵심 포인트</div>
                <ul className="list-disc list-inside text-xs space-y-0.5">
                  {earningsSummary.highlights.map((h: string, i: number) => (
                    <li key={i}>{h}</li>
                  ))}
                </ul>
              </div>
            )}
            {earningsSummary.outlook && (
              <div>
                <div className="text-[10px] font-medium text-muted-foreground">전망</div>
                <p className="text-xs">{earningsSummary.outlook}</p>
              </div>
            )}
          </div>
        )
      )}
    </div>
  )
}
