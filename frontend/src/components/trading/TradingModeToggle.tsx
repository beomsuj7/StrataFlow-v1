'use client'

import { useEffect, useState } from 'react'
import { Switch } from '@/components/ui/switch'
import { Badge } from '@/components/ui/badge'
import { useTradingStore } from '@/stores/trading-store'
import { useKisMode } from '@/stores/connection-store'
import { useBotMode, useSetBotMode } from '@/lib/hooks/use-queries'
import { Shield, AlertTriangle } from 'lucide-react'
import toast from 'react-hot-toast'

/**
 * TradingModeToggle -- Paper/Live 트레이딩 모드 전환 컴포넌트
 * 
 * Features:
 * - Switch toggle for paper/live mode
 * - Visual indicator (green=paper safe, red=live danger)
 * - Persists to Redis via backend + localStorage via Zustand
 * - Confirmation dialog before switching to live mode
 */
export function TradingModeToggle() {
  const tradingMode = useTradingStore((state) => state.tradingMode)
  const setTradingMode = useTradingStore((state) => state.setTradingMode)
  const kisMode = useKisMode()
  const [confirmLive, setConfirmLive] = useState(false)

  // Sync mode from server via centralized hook
  const { data: modeData, isError: modeError } = useBotMode()
  const setModeMutation = useSetBotMode()

  useEffect(() => {
    if (modeData?.mode === 'local' || modeData?.mode === 'paper' || modeData?.mode === 'live') {
      setTradingMode(modeData.mode)
    }
  }, [modeData, setTradingMode])

  useEffect(() => {
    if (modeError) {
      setTradingMode('paper')
      toast.error('트레이딩 모드를 서버에서 확인할 수 없습니다. 안전을 위해 모의 모드로 설정됩니다.', { duration: 5000 })
    }
  }, [modeError, setTradingMode])

  const handleToggle = () => {
    if (tradingMode === 'local') {
      // local mode cannot be toggled from UI — it's a server-side config
      toast.error('로컬 모드에서는 모드 전환이 불가합니다. 서버 설정(KIS_MODE)을 변경하세요.')
      return
    }

    const newMode = tradingMode === 'paper' ? 'live' : 'paper'

    // Require confirmation before switching to live
    if (newMode === 'live' && !confirmLive) {
      setConfirmLive(true)
      return
    }

    setConfirmLive(false)

    setModeMutation.mutate(newMode, {
      onSuccess: (res) => {
        setTradingMode(newMode)
        toast.success(res.message || `${newMode === 'paper' ? 'KIS 모의투자' : 'KIS 실전투자'} 모드로 전환됨`)
      },
      onError: () => toast.error('모드 전환에 실패했습니다'),
    })
  }

  const cancelLive = () => {
    setConfirmLive(false)
  }

  const isPaper = tradingMode === 'paper'
  const isLocal = tradingMode === 'local'
  const isLive = tradingMode === 'live'

  const kisLabel = kisMode === 'real' ? '실전 서버' : kisMode === 'paper' ? '모의 서버' : kisMode === 'local' ? '로컬' : ''

  return (
    <div className="flex items-center gap-3" data-testid="trading-mode-toggle">
      {/* KIS Server Mode Badge */}
      {kisLabel && (
        <Badge
          variant="outline"
          className={`text-[10px] px-1.5 py-0.5 ${
            kisMode === 'real'
              ? 'border-blue-500 text-blue-600 dark:text-blue-400'
              : kisMode === 'paper'
                ? 'border-amber-500 text-amber-600 dark:text-amber-400'
                : 'border-gray-400 text-gray-500 dark:text-gray-400'
          }`}
        >
          KIS: {kisLabel}
        </Badge>
      )}

      {/* Bot Trading Mode Badge */}
      <Badge
        variant={isLive ? 'destructive' : 'default'}
        className={`flex items-center gap-1.5 px-3 py-1 text-xs font-semibold ${
          isLocal
            ? 'bg-gray-100 text-gray-600 dark:bg-gray-800/30 dark:text-gray-400'
            : isPaper
              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-400'
              : 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-400'
        }`}
      >
        {isLive ? (
          <AlertTriangle className="h-3.5 w-3.5" />
        ) : (
          <Shield className="h-3.5 w-3.5" />
        )}
        {isLocal ? '로컬 시뮬레이션' : isPaper ? 'KIS 모의투자' : 'KIS 실전투자'}
      </Badge>

      {/* Confirm Dialog (inline) */}
      {confirmLive ? (
        <div className="flex items-center gap-2 animate-in fade-in slide-in-from-left-2 duration-200">
          <span className="text-xs text-destructive font-medium">
            실전 모드로 전환하시겠습니까?
          </span>
          <button
            onClick={handleToggle}
            disabled={setModeMutation.isPending}
            className="text-xs font-semibold px-2 py-0.5 rounded bg-red-600 text-white hover:bg-red-700 disabled:opacity-50 transition-colors"
            aria-label="실전 모드 전환 확인"
          >
            확인
          </button>
          <button
            onClick={cancelLive}
            className="text-xs font-semibold px-2 py-0.5 rounded bg-muted text-muted-foreground hover:bg-muted/80 transition-colors"
            aria-label="실전 모드 전환 취소"
          >
            취소
          </button>
        </div>
      ) : (
        <>
          {/* Toggle Switch */}
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground">모의</span>
            <Switch
              checked={isLive}
              onCheckedChange={handleToggle}
              disabled={setModeMutation.isPending || isLocal}
              className="data-[state=checked]:bg-red-600"
              aria-label={isLive ? '모의 매매 모드 전환' : isPaper ? '실전 매매 모드 전환' : '로컬 모드 (전환 불가)'}
            />
            <span className="text-xs text-muted-foreground">실전</span>
          </div>
        </>
      )}
    </div>
  )
}
