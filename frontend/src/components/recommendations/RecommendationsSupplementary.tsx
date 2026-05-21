'use client'

import { useState, useEffect } from 'react'
import { Card, CardContent } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Badge } from '@/components/ui/badge'
import { Loader2, Search, TrendingUp, TrendingDown } from 'lucide-react'
import { kisPrice, kisRate } from '@/lib/utils'
import {
  useKisInvestOpbysec,
  useKisIndicatorTrendDaily,
  useKisIndicatorTrendMinute,
  useKisCompareStocks,
  useKisNewlyListed,
  useKisExpirationStocks,
} from '@/lib/hooks/use-kis-queries'
import { usePredictionForecast } from '@/lib/hooks/use-prediction-queries'
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceLine } from 'recharts'

function InvestOpinionPanel({ defaultSymbol }: { defaultSymbol?: string }) {
  const [symbol, setSymbol] = useState(defaultSymbol ?? '')
  const [input, setInput] = useState(defaultSymbol ?? '')
  useEffect(() => { if (defaultSymbol) { setSymbol(defaultSymbol); setInput(defaultSymbol) } }, [defaultSymbol])
  const { data, isLoading } = useKisInvestOpbysec(symbol)
  const items = (data ?? []) as Record<string, string>[]
  return (
    <Card><CardContent className="p-4">
      <h3 className="text-sm font-semibold mb-2">증권사별 투자의견</h3>
      <div className="flex gap-2 mb-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : items.length > 0 ? (
        <div className="max-h-48 overflow-y-auto space-y-1">
          {items.slice(0, 15).map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
              <span className="font-medium">{r.mbcr_name ?? r.broker ?? '-'}</span>
              <Badge variant="outline" className="text-[10px]">{r.invt_opnn ?? r.opinion ?? '-'}</Badge>
              <span>{kisPrice(r.stck_prpr ?? r.target)}</span>
              <span className="text-muted-foreground">{r.rgbf_date ?? r.date ?? '-'}</span>
            </div>
          ))}
        </div>
      ) : <p className="text-xs text-muted-foreground">{symbol ? '데이터 없음' : '종목코드 입력'}</p>}
    </CardContent></Card>
  )
}

function IndicatorPanel({ defaultSymbol }: { defaultSymbol?: string }) {
  const [symbol, setSymbol] = useState(defaultSymbol ?? '')
  const [input, setInput] = useState(defaultSymbol ?? '')
  useEffect(() => { if (defaultSymbol) { setSymbol(defaultSymbol); setInput(defaultSymbol) } }, [defaultSymbol])
  const { data: dailyData, isLoading: dailyLoading } = useKisIndicatorTrendDaily(symbol)
  const { data: minData, isLoading: minLoading } = useKisIndicatorTrendMinute(symbol)
  const dailyItems = (dailyData ?? []) as Record<string, string>[]
  const minItems = (minData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbol(input.trim())} placeholder="종목코드" className="text-xs h-8" />
        <Button size="sm" onClick={() => setSymbol(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
      </div>
      {symbol && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">기술지표 (일)</h4>
            {dailyLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : dailyItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">
                {dailyItems.slice(0, 10).map((r, i) => (
                  <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                    <span className="text-muted-foreground">{r.stck_bsop_date ?? '-'}</span>
                    <span>{kisPrice(r.stck_clpr)}</span>
                    <span>MA5: {r.mod_yn5 ?? '-'}</span>
                  </div>
                ))}
              </div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
          <Card><CardContent className="p-3">
            <h4 className="text-xs font-semibold mb-1">기술지표 (분)</h4>
            {minLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : minItems.length > 0 ? (
              <div className="max-h-40 overflow-y-auto space-y-0.5">
                {minItems.slice(0, 10).map((r, i) => (
                  <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                    <span className="text-muted-foreground">{r.stck_cntg_hour ?? '-'}</span>
                    <span>{kisPrice(r.stck_prpr)}</span>
                  </div>
                ))}
              </div>
            ) : <p className="text-xs text-muted-foreground">없음</p>}
          </CardContent></Card>
        </div>
      )}
    </div>
  )
}

function CompareNewPanel({ defaultSymbol }: { defaultSymbol?: string }) {
  const [symbols, setSymbols] = useState(defaultSymbol ?? '')
  const [input, setInput] = useState(defaultSymbol ?? '')
  useEffect(() => { if (defaultSymbol) { setSymbols(defaultSymbol); setInput(defaultSymbol) } }, [defaultSymbol])
  const { data: cmpData, isLoading: cmpLoading } = useKisCompareStocks(symbols)
  const { data: newData, isLoading: newLoading } = useKisNewlyListed()
  const { data: expData, isLoading: expLoading } = useKisExpirationStocks()
  const cmpItems = (cmpData ?? []) as Record<string, string>[]
  const newItems = (newData ?? []) as Record<string, string>[]
  const expItems = (expData ?? []) as Record<string, string>[]
  return (
    <div className="space-y-3">
      <Card><CardContent className="p-4">
        <h3 className="text-sm font-semibold mb-2">종목 비교</h3>
        <div className="flex gap-2 mb-2">
          <Input value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && setSymbols(input.trim())} placeholder="종목코드 (콤마 구분)" className="text-xs h-8" />
          <Button size="sm" onClick={() => setSymbols(input.trim())}><Search className="h-3.5 w-3.5" /></Button>
        </div>
        {cmpLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : cmpItems.length > 0 ? (
          <div className="max-h-40 overflow-y-auto space-y-0.5">{cmpItems.map((r, i) => (
            <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
              <span className="font-medium">{r.hts_kor_isnm ?? '-'}</span>
              <span>{kisPrice(r.stck_prpr)}</span>
              <span className={Number(r.prdy_ctrt ?? 0) >= 0 ? 'text-red-500' : 'text-blue-500'}>{kisRate(r.prdy_ctrt)}</span>
            </div>
          ))}</div>
        ) : <p className="text-xs text-muted-foreground">{symbols ? '데이터 없음' : '종목코드 입력'}</p>}
      </CardContent></Card>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">신규 상장</h4>
          {newLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : newItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-0.5">{newItems.slice(0, 10).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                <span>{r.hts_kor_isnm ?? r.name ?? '-'}</span>
                <span className="text-muted-foreground">{r.scts_mket_lstg_dt ?? r.date ?? '-'}</span>
              </div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
        <Card><CardContent className="p-3">
          <h4 className="text-xs font-semibold mb-1">만기/권리 도래</h4>
          {expLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : expItems.length > 0 ? (
            <div className="max-h-40 overflow-y-auto space-y-0.5">{expItems.slice(0, 10).map((r, i) => (
              <div key={i} className="flex justify-between text-xs border-b last:border-0 py-0.5">
                <span>{r.hts_kor_isnm ?? r.name ?? '-'}</span>
                <Badge variant="secondary" className="text-[10px]">{r.event_type ?? '-'}</Badge>
              </div>
            ))}</div>
          ) : <p className="text-xs text-muted-foreground">없음</p>}
        </CardContent></Card>
      </div>
    </div>
  )
}

function ForecastPanel({ defaultSymbol }: { defaultSymbol?: string }) {
  const symbol = defaultSymbol ?? ''
  const { data: forecast, isLoading: fLoading, isError: fError } = usePredictionForecast(symbol, 30, { enabled: !!symbol })

  if (!symbol) return <p className="text-xs text-muted-foreground p-4">종목을 선택하세요</p>
  if (fLoading) return <div className="flex items-center justify-center py-8"><Loader2 className="h-5 w-5 animate-spin" /></div>
  if (fError || !forecast) return <p className="text-xs text-muted-foreground p-4">예측 데이터를 불러올 수 없습니다 (최소 20일 OHLCV 필요)</p>

  // 과거 구간: 실제 가격 + 모델 적합값 (historical_fit)
  const histFit = forecast.historical_fit ?? []
  const historyData = histFit.map((hp) => ({
    date: hp.date.slice(5, 10),
    actual: Math.round(hp.actual_price),
    fitted: Math.round(hp.fitted_price),
    predicted: null as number | null,
    lower: null as number | null,
    upper: null as number | null,
  }))

  // 미래 30일 예측 가격
  const forecastData = forecast.forecast_points.map((fp) => ({
    date: new Date(fp.date).toLocaleDateString('ko-KR', { month: 'numeric', day: 'numeric' }).replace('. ', '/').replace('.', ''),
    actual: null as number | null,
    fitted: null as number | null,
    predicted: Math.round(fp.predicted_price),
    lower: Math.round(fp.lower_bound),
    upper: Math.round(fp.upper_bound),
  }))

  // 과거 마지막 점과 예측 첫 점 연결 (연속선)
  const lastActual = historyData[historyData.length - 1]
  if (lastActual && forecastData.length > 0) {
    forecastData[0].actual = lastActual.actual
    forecastData[0].fitted = lastActual.fitted
  }

  const chartData = [...historyData, ...forecastData]
  const todayIdx = historyData.length - 1

  const trendUp = forecast.trend_direction.includes('up')
  const TrendIcon = trendUp ? TrendingUp : TrendingDown

  const modelLabel: Record<string, string> = { prophet: 'Prophet', ema_trend: 'EMA 추세', arima: 'ARIMA' }

  return (
    <Card><CardContent className="p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold">AI 주가 예측 ({modelLabel[forecast.model_type] ?? forecast.model_type})</h3>
        <div className="flex items-center gap-2">
          <Badge variant={trendUp ? 'default' : 'destructive'} className="text-xs">
            <TrendIcon className="h-3 w-3 mr-1" />
            {forecast.predicted_return_pct > 0 ? '+' : ''}{forecast.predicted_return_pct.toFixed(1)}%
          </Badge>
          <span className="text-[10px] text-muted-foreground">신뢰도 {(forecast.confidence_score * 100).toFixed(0)}%</span>
        </div>
      </div>
      <div className="flex gap-3 mb-2 text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1"><span className="inline-block w-3 h-0.5 bg-blue-500" /> 실제 가격</span>
        <span className="flex items-center gap-1"><span className="inline-block w-3 h-0.5 bg-emerald-500" style={{borderStyle:'dashed'}} /> 모델 적합</span>
        <span className="flex items-center gap-1"><span className="inline-block w-3 h-0.5 bg-orange-500" /> 미래 예측</span>
        <span className="flex items-center gap-1"><span className="inline-block w-3 h-2 bg-orange-100 border border-orange-200" /> 신뢰 구간</span>
      </div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={chartData} margin={{ top: 5, right: 10, bottom: 5, left: 5 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis dataKey="date" tick={{ fontSize: 9 }} interval={Math.floor(chartData.length / 8)} />
            <YAxis tick={{ fontSize: 9 }} domain={['auto', 'auto']} tickFormatter={(v: number) => `${(v / 10000).toFixed(1)}만`} />
            <Tooltip
              formatter={(value: any, name: string) => {
                if (value == null) return ['-', name]
                const label = name === 'actual' ? '실제' : name === 'fitted' ? '모델 적합' : name === 'predicted' ? '예측' : name === 'upper' ? '상한' : '하한'
                return [`${Number(value).toLocaleString('ko-KR')}원`, label]
              }}
              labelStyle={{ fontSize: 11 }}
              contentStyle={{ fontSize: 11 }}
            />
            <ReferenceLine x={chartData[todayIdx]?.date} stroke="#888" strokeDasharray="4 4" label={{ value: '오늘', fontSize: 9, position: 'top' }} />
            <Area type="monotone" dataKey="upper" stroke="none" fill="#fed7aa" fillOpacity={0.4} connectNulls={false} />
            <Area type="monotone" dataKey="lower" stroke="none" fill="#ffffff" fillOpacity={1} connectNulls={false} />
            <Area type="monotone" dataKey="actual" stroke="#3b82f6" fill="#dbeafe" fillOpacity={0.2} strokeWidth={2} connectNulls={false} dot={false} />
            <Area type="monotone" dataKey="fitted" stroke="#10b981" fill="none" strokeWidth={1.5} strokeDasharray="4 2" connectNulls={false} dot={false} />
            <Area type="monotone" dataKey="predicted" stroke="#f97316" fill="#ffedd5" fillOpacity={0.3} strokeWidth={2} connectNulls={false} dot={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <div className="flex justify-between mt-2">
        <span className="text-[10px] text-muted-foreground">
          과거 {histFit.length}일 (실제 vs 모델) + 미래 30일 예측
        </span>
        {forecast.mape != null && (
          <span className="text-[10px] text-muted-foreground">MAPE: {forecast.mape.toFixed(1)}%</span>
        )}
      </div>
    </CardContent></Card>
  )
}

export default function RecommendationsSupplementary({ symbol }: { symbol?: string }) {
  const [tab, setTab] = useState('forecast')
  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="forecast">AI 예측</TabsTrigger>
        <TabsTrigger value="opinion">투자의견</TabsTrigger>
        <TabsTrigger value="indicator">기술지표</TabsTrigger>
        <TabsTrigger value="compare">비교/신규</TabsTrigger>
      </TabsList>
      <TabsContent value="forecast" className="mt-3"><ForecastPanel defaultSymbol={symbol} /></TabsContent>
      <TabsContent value="opinion" className="mt-3"><InvestOpinionPanel defaultSymbol={symbol} /></TabsContent>
      <TabsContent value="indicator" className="mt-3"><IndicatorPanel defaultSymbol={symbol} /></TabsContent>
      <TabsContent value="compare" className="mt-3"><CompareNewPanel defaultSymbol={symbol} /></TabsContent>
    </Tabs>
  )
}
