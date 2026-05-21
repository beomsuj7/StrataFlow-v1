'use client'

import { useState, useEffect } from 'react'
import { systemApi } from '@/lib/api'
import { useServiceStatus } from '@/stores/connection-store'
import { useUserPreferences, useUpdatePreferences, useAccountSync, useUnifiedPositions } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Badge } from '@/components/ui/badge'
import {
  Key,
  Loader2,
  Landmark,
  CheckCircle2,
  XCircle,
  ExternalLink,
  RefreshCw,
  DollarSign,
  Wallet,
  AlertCircle,
} from 'lucide-react'
import { toast } from 'react-hot-toast'
import { cn } from '@/lib/utils'
import { useUserSettingsStore } from '@/stores/user-settings-store'

/**
 * KIS (한국투자증권) API 연동 설정 탭
 * - 연결 상태 확인
 * - 계좌번호 설정 & 저장
 * - 계좌 동기화 & 잔고 표시
 * - 설정 가이드
 */
export default function KISIntegrationTab() {
  const kisStore = useServiceStatus('kisApi')
  const prefsQuery = useUserPreferences()
  const updatePrefsMutation = useUpdatePreferences({
    onSuccess: (_data, variables) => {
      toast.success('설정 저장됨', { icon: '[OK]' })
      // Sync to Zustand so portfolio/account pages get the updated account number
      const acctNum = (variables as Record<string, unknown>).kisAccountNumber as string | undefined
      if (acctNum !== undefined) {
        useUserSettingsStore.getState().updateSettings({ accountNumber: acctNum })
      }
    },
    onError: () => toast.error('설정 저장 실패', { icon: '[FAIL]' }),
  })

  const [kisAccountNumber, setKisAccountNumber] = useState('')
  const [kisChecking, setKisChecking] = useState(false)
  const [kisHealthResult, setKisHealthResult] = useState<{ healthy: boolean; message: string } | null>(null)
  const [kisSyncError, setKisSyncError] = useState<string | null>(null)
  const [kisSyncedAt, setKisSyncedAt] = useState<string | null>(null)

  // KIS-first unified data (KIS API 우선, DB 폴백)
  const { accountSummary: kisAcct, summary: unifiedSummary } = useUnifiedPositions()
  const kisBalance = kisAcct.cashBalance > 0 || kisAcct.totalEvaluation > 0
    ? {
        cash_balance: kisAcct.cashBalance,
        available_cash: kisAcct.availableCash,
        reserved_cash: Math.max(0, kisAcct.cashBalance - kisAcct.availableCash),
        total_value: kisAcct.totalEvaluation,
        total_pnl: kisAcct.totalPnL,
        position_count: unifiedSummary.positions.length,
      }
    : null

  // Use hook-based sync mutation
  const syncMutation = useAccountSync({
    onSuccess: (result) => {
      setKisSyncedAt(result.timestamp)
      toast.success(`계좌 동기화 완료 (포지션 ${result.positions_synced}개)`, { icon: '[OK]' })
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : '계좌 동기화 실패'
      setKisSyncError(msg)
      toast.error(msg, { icon: '[FAIL]' })
    },
  })

  useEffect(() => {
    if (prefsQuery.data) {
      const p = prefsQuery.data as Record<string, unknown>
      const acctNum = (p.kisAccountNumber as string) ?? ''
      setKisAccountNumber(acctNum)
      // Sync backend preference → Zustand store on initial load
      const storeAcct = useUserSettingsStore.getState().accountNumber
      if (acctNum.trim() && acctNum !== storeAcct) {
        useUserSettingsStore.getState().updateSettings({ accountNumber: acctNum })
      }
    }
  }, [prefsQuery.data])

  return (
    <div className="grid gap-6 max-w-2xl">
      {prefsQuery.isError && (
        <div className="flex items-center gap-3 p-3 rounded-lg border border-destructive/50 bg-destructive/5">
          <AlertCircle className="h-5 w-5 text-destructive shrink-0" />
          <div className="flex-1">
            <p className="text-sm font-medium text-destructive">KIS 설정을 불러오지 못했습니다</p>
          </div>
          <button className="text-sm text-primary hover:underline" onClick={() => prefsQuery.refetch()}>재시도</button>
        </div>
      )}
      {/* Connection Status */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Landmark className="h-5 w-5" />
            KIS API 연결 상태
          </CardTitle>
          <CardDescription>
            한국투자증권 API 서버 연결 상태를 확인합니다
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex items-center gap-3">
            <Button
              variant="outline"
              size="sm"
              disabled={kisChecking}
              onClick={async () => {
                setKisChecking(true)
                setKisHealthResult(null)
                try {
                  const health = await systemApi.getDetailedHealth()
                  const kisStatus = health.services?.kis_api
                  if (kisStatus === 'healthy' || kisStatus === 'ok') {
                    setKisHealthResult({ healthy: true, message: 'KIS API 연결 정상' })
                  } else if (kisStatus) {
                    setKisHealthResult({ healthy: false, message: `KIS API 상태: ${kisStatus}` })
                  } else {
                    setKisHealthResult({
                      healthy: health.status === 'healthy',
                      message: health.status === 'healthy' ? '서버 정상 (KIS 상태 별도 확인)' : `서버 상태: ${health.status}`
                    })
                  }
                } catch {
                  setKisHealthResult({ healthy: false, message: '서버에 연결할 수 없습니다' })
                } finally {
                  setKisChecking(false)
                }
              }}
            >
              {kisChecking ? <Loader2 className="h-4 w-4 animate-spin mr-1" /> : null}
              연결 테스트
            </Button>
            {kisHealthResult && (
              <div className={cn('flex items-center gap-2 text-sm', kisHealthResult.healthy ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400')}>
                {kisHealthResult.healthy ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
                {kisHealthResult.message}
              </div>
            )}
          </div>

          {/* Store-based persistent status (updated by centralized monitor) */}
          <div className="flex items-center gap-2 text-sm">
            <span className={cn(
              'inline-block h-2.5 w-2.5 rounded-full',
              kisStore.status === 'connected' ? 'bg-green-500' :
              kisStore.status === 'degraded' ? 'bg-yellow-500' :
              kisStore.status === 'checking' ? 'bg-blue-400 animate-pulse' : 'bg-red-500'
            )} />
            <span className="text-muted-foreground">
              {kisStore.status === 'connected' ? 'KIS API 연결됨' :
               kisStore.status === 'degraded' ? 'KIS API 불안정' :
               kisStore.status === 'checking' ? '확인 중...' : 'KIS API 연결 안 됨'}
            </span>
            {kisStore.lastChecked && (
              <span className="text-xs text-muted-foreground/60">
                (마지막 확인: {new Date(kisStore.lastChecked).toLocaleTimeString('ko-KR')})
              </span>
            )}
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>계좌 번호 설정</CardTitle>
          <CardDescription>
            거래에 사용할 KIS 계좌번호를 설정합니다 (예: 50160561-01)
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="kis-account">계좌번호</Label>
            <div className="flex gap-2">
              <Input
                id="kis-account"
                placeholder="XXXXXXXX-XX"
                value={kisAccountNumber}
                onChange={e => setKisAccountNumber(e.target.value)}
                className="max-w-xs font-mono"
                data-testid="kis-account-input"
                aria-label="KIS 계좌번호"
              />
              <Button
                size="sm"
                disabled={updatePrefsMutation.isPending}
                data-testid="kis-account-save"
                onClick={() => {
                  const trimmed = kisAccountNumber.trim()
                  if (trimmed && !/^\d{8}-\d{2}$/.test(trimmed)) {
                    toast.error('계좌번호 형식이 올바르지 않습니다 (예: 50160561-01)', { icon: '[WARN]' })
                    return
                  }
                  updatePrefsMutation.mutate({ kisAccountNumber: trimmed })
                }}
              >
                {updatePrefsMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin mr-1" /> : null}
                저장
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              한국투자증권 계좌번호를 입력하세요. 모의투자 계좌도 사용 가능합니다.
            </p>
          </div>
          {/* Account Sync Button */}
          <div className="pt-2 border-t">
            <div className="flex items-center gap-3">
              <Button
                variant="outline"
                size="sm"
                disabled={syncMutation.isPending || !kisAccountNumber.trim()}
                onClick={() => {
                  setKisSyncError(null)
                  syncMutation.mutate({ account_number: kisAccountNumber.trim(), force_sync: true })
                }}
              >
                {syncMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin mr-1" /> : <RefreshCw className="h-4 w-4 mr-1" />}
                계좌 동기화
              </Button>
              {kisSyncedAt && (
                <span className="text-xs text-muted-foreground">
                  마지막 동기화: {new Date(kisSyncedAt).toLocaleString('ko-KR')}
                </span>
              )}
              {kisSyncError && (
                <span className="text-xs text-red-600 dark:text-red-400">{kisSyncError}</span>
              )}
            </div>
            {!kisAccountNumber.trim() && (
              <p className="text-xs text-amber-600 dark:text-amber-400 mt-1">계좌번호를 먼저 입력하세요</p>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Account Balance & Reserved Cash */}
      {kisBalance && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Wallet className="h-5 w-5" />
              잔고 & 예약금(Reserved Cash)
            </CardTitle>
            <CardDescription>
              KIS 계좌 잔고 현황 및 주문 예약금 상태
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {/* Balance Overview */}
            <div className="grid grid-cols-2 gap-4">
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">총 잔고</p>
                <p className="text-lg font-bold font-mono">
                  {kisBalance.cash_balance.toLocaleString('ko-KR')}
                  <span className="text-xs text-muted-foreground ml-1">원</span>
                </p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">가용 잔고</p>
                <p className="text-lg font-bold font-mono text-green-600 dark:text-green-400">
                  {kisBalance.available_cash.toLocaleString('ko-KR')}
                  <span className="text-xs text-muted-foreground ml-1">원</span>
                </p>
              </div>
            </div>

            {/* Reserved Cash Bar */}
            {(() => {
              const reserved = (kisBalance.reserved_cash ?? 0) > 0
                ? kisBalance.reserved_cash!
                : Math.max(0, kisBalance.cash_balance - kisBalance.available_cash)
              const pct = kisBalance.cash_balance > 0
                ? Math.round((reserved / kisBalance.cash_balance) * 100)
                : 0
              return (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <DollarSign className="h-4 w-4 text-amber-500 dark:text-amber-400" />
                      <span className="text-sm font-medium">예약금 (주문 대기 중)</span>
                    </div>
                    <span className="text-sm font-mono font-bold text-amber-600 dark:text-amber-400">
                      {reserved.toLocaleString('ko-KR')}원
                    </span>
                  </div>
                  <div className="w-full bg-muted rounded-full h-3 overflow-hidden">
                    <div
                      className={cn(
                        'h-full rounded-full transition-all',
                        pct > 80 ? 'bg-red-500' : pct > 50 ? 'bg-amber-500' : 'bg-green-500'
                      )}
                      style={{ width: `${Math.min(pct, 100)}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-xs text-muted-foreground">
                    <span>예약금: {pct}%</span>
                    <span>가용: {100 - pct}%</span>
                  </div>
                </div>
              )
            })()}

            {/* Extra Info */}
            {(kisBalance.total_value != null || kisBalance.position_count != null) && (
              <div className="grid grid-cols-3 gap-3 pt-2 border-t">
                {kisBalance.total_value != null && (
                  <div className="text-center">
                    <p className="text-xs text-muted-foreground">총 평가</p>
                    <p className="text-sm font-mono font-medium">{kisBalance.total_value.toLocaleString('ko-KR')}원</p>
                  </div>
                )}
                {kisBalance.total_pnl != null && (
                  <div className="text-center">
                    <p className="text-xs text-muted-foreground">총 손익</p>
                    <p className={cn('text-sm font-mono font-medium', (kisBalance.total_pnl ?? 0) >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400')}>
                      {(kisBalance.total_pnl ?? 0) >= 0 ? '+' : ''}{kisBalance.total_pnl!.toLocaleString('ko-KR')}원
                    </p>
                  </div>
                )}
                {kisBalance.position_count != null && (
                  <div className="text-center">
                    <p className="text-xs text-muted-foreground">포지션</p>
                    <p className="text-sm font-mono font-medium">{kisBalance.position_count}종목</p>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Setup Guide */}
      <Card className="border-blue-500/30">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Key className="h-5 w-5 text-blue-500 dark:text-blue-400" />
            KIS API 설정 가이드
          </CardTitle>
          <CardDescription>
            한국투자증권 오픈API를 사용하기 위한 설정 방법
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            <ol className="space-y-3 text-sm">
              <li className="flex items-start gap-3">
                <Badge variant="outline" className="mt-0.5 shrink-0">1</Badge>
                <div>
                  <p className="font-medium">한국투자증권 계좌 개설</p>
                  <p className="text-muted-foreground">한국투자증권에서 주식 계좌를 개설하세요. 모의투자 계좌도 사용할 수 있습니다.</p>
                </div>
              </li>
              <li className="flex items-start gap-3">
                <Badge variant="outline" className="mt-0.5 shrink-0">2</Badge>
                <div>
                  <p className="font-medium">KIS Developers 가입</p>
                  <p className="text-muted-foreground">
                    <a href="https://apiportal.koreainvestment.com" target="_blank" rel="noopener noreferrer" className="text-blue-500 dark:text-blue-400 hover:underline inline-flex items-center gap-1">
                      KIS Developers 포털 <ExternalLink className="h-3 w-3" />
                    </a>
                    에서 회원가입 후 앱을 등록하세요.
                  </p>
                </div>
              </li>
              <li className="flex items-start gap-3">
                <Badge variant="outline" className="mt-0.5 shrink-0">3</Badge>
                <div>
                  <p className="font-medium">API 키 발급</p>
                  <p className="text-muted-foreground">
                    앱 등록 후 발급받은 <code className="bg-muted px-1 rounded text-xs">APP KEY</code>와 <code className="bg-muted px-1 rounded text-xs">APP SECRET</code>을 서버 환경변수에 설정하세요.
                  </p>
                </div>
              </li>
              <li className="flex items-start gap-3">
                <Badge variant="outline" className="mt-0.5 shrink-0">4</Badge>
                <div>
                  <p className="font-medium">계좌번호 입력</p>
                  <p className="text-muted-foreground">위 &quot;계좌 번호 설정&quot; 섹션에서 거래할 계좌번호를 입력하고 저장하세요.</p>
                </div>
              </li>
              <li className="flex items-start gap-3">
                <Badge variant="outline" className="mt-0.5 shrink-0">5</Badge>
                <div>
                  <p className="font-medium">연결 테스트</p>
                  <p className="text-muted-foreground">&quot;연결 테스트&quot; 버튼으로 API 연결 상태를 확인하세요.</p>
                </div>
              </li>
            </ol>

            <div className="rounded-lg bg-muted/50 p-4 text-sm">
              <p className="font-medium mb-2">환경 변수 설정 (서버 관리자)</p>
              <div className="font-mono text-xs space-y-1 text-muted-foreground">
                <p>KIS_APP_KEY=발급받은_APP_KEY</p>
                <p>KIS_APP_SECRET=발급받은_APP_SECRET</p>
                <p>KIS_ACCOUNT_NO=계좌번호</p>
                <p>KIS_MODE=paper  # local (로컬), paper (모의), real (실전)</p>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
