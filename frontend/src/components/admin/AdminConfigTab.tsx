'use client'

import { useState, useCallback } from 'react'
import { useUpdateConfig } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Loader2, Save, AlertCircle } from 'lucide-react'
import { toast } from 'react-hot-toast'
import { Switch } from '@/components/ui/switch'
import { cn } from '@/lib/utils'

type ConfigKey = 'log_level' | 'rate_limit_enabled' | 'maintenance_mode'

interface ConfigState {
  log_level: string
  rate_limit_enabled: boolean
  maintenance_mode: boolean
}

const INITIAL_CONFIG: ConfigState = {
  log_level: 'INFO',
  rate_limit_enabled: true,
  maintenance_mode: false,
}

export default function AdminConfigTab() {
  const [config, setConfig] = useState<ConfigState>(INITIAL_CONFIG)
  const [dirty, setDirty] = useState<Set<ConfigKey>>(new Set())
  const [savingKey, setSavingKey] = useState<ConfigKey | null>(null)

  const updateConfigMutation = useUpdateConfig()

  const updateField = useCallback(<K extends ConfigKey>(key: K, value: ConfigState[K]) => {
    setConfig(prev => ({ ...prev, [key]: value }))
    setDirty(prev => new Set(prev).add(key))
  }, [])

  const saveField = useCallback((key: ConfigKey) => {
    setSavingKey(key)
    updateConfigMutation.mutate(
      { key, value: config[key] },
      {
        onSuccess: (data) => {
          toast.success(data.message || '설정이 업데이트되었습니다')
          setDirty(prev => {
            const next = new Set(prev)
            next.delete(key)
            return next
          })
          setSavingKey(null)
        },
        onError: () => {
          toast.error(`'${key}' 설정 업데이트 실패`)
          setSavingKey(null)
        },
      },
    )
  }, [config, updateConfigMutation])

  const saveAll = useCallback(async () => {
    const keys = Array.from(dirty) as ConfigKey[]
    if (keys.length === 0) return

    for (const key of keys) {
      setSavingKey(key)
      try {
        await updateConfigMutation.mutateAsync({ key, value: config[key] })
        setDirty(prev => {
          const next = new Set(prev)
          next.delete(key)
          return next
        })
      } catch {
        toast.error(`'${key}' 설정 업데이트 실패`)
        setSavingKey(null)
        return
      }
    }
    setSavingKey(null)
    toast.success('모든 설정이 업데이트되었습니다')
  }, [dirty, config, updateConfigMutation])

  return (
    <Card className="max-w-2xl">
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle>런타임 구성</CardTitle>
            <CardDescription>서비스 재시작 없이 시스템 설정 수정</CardDescription>
          </div>
          {dirty.size > 0 && (
            <Badge variant="outline" className="text-amber-600 border-amber-500/30 bg-amber-500/10">
              {dirty.size}개 변경됨
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-6">
        {/* Log Level */}
        <div className={cn(
          'p-4 rounded-lg border transition-colors',
          dirty.has('log_level') ? 'border-amber-500/50 bg-amber-500/5' : 'border-transparent',
        )}>
          <div className="flex items-center justify-between mb-2">
            <label className="text-sm font-medium">로그 레벨</label>
            {dirty.has('log_level') && (
              <Button
                variant="ghost"
                size="sm"
                className="h-7 text-xs"
                disabled={savingKey === 'log_level'}
                onClick={() => saveField('log_level')}
              >
                {savingKey === 'log_level' ? (
                  <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                ) : (
                  <Save className="mr-1 h-3 w-3" />
                )}
                저장
              </Button>
            )}
          </div>
          <select
            value={config.log_level}
            onChange={(e) => updateField('log_level', e.target.value)}
            className="w-full px-4 py-2 border rounded-lg bg-background"
          >
            <option value="DEBUG">DEBUG</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>
        </div>

        {/* Rate Limit */}
        <div className={cn(
          'p-4 rounded-lg border transition-colors',
          dirty.has('rate_limit_enabled') ? 'border-amber-500/50 bg-amber-500/5' : 'border-transparent',
        )}>
          <div className="flex items-center justify-between">
            <div className="space-y-0.5">
              <p className="text-sm font-medium">속도 제한</p>
              <p className="text-xs text-muted-foreground">API 보호를 위한 속도 제한 활성화</p>
            </div>
            <div className="flex items-center gap-2">
              {dirty.has('rate_limit_enabled') && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 text-xs"
                  disabled={savingKey === 'rate_limit_enabled'}
                  onClick={() => saveField('rate_limit_enabled')}
                >
                  {savingKey === 'rate_limit_enabled' ? (
                    <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                  ) : (
                    <Save className="mr-1 h-3 w-3" />
                  )}
                  저장
                </Button>
              )}
              <Switch
                checked={config.rate_limit_enabled}
                onCheckedChange={(checked) => updateField('rate_limit_enabled', checked)}
              />
            </div>
          </div>
        </div>

        {/* Maintenance Mode */}
        <div className={cn(
          'p-4 rounded-lg border transition-colors',
          dirty.has('maintenance_mode') ? 'border-amber-500/50 bg-amber-500/5' : 'border-transparent',
          config.maintenance_mode && 'border-red-500/50 bg-red-500/5',
        )}>
          <div className="flex items-center justify-between">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2">
                <p className="text-sm font-medium">유지보수 모드</p>
                {config.maintenance_mode && (
                  <Badge variant="destructive" className="text-[10px] px-1.5 py-0">활성</Badge>
                )}
              </div>
              <p className="text-xs text-muted-foreground">시스템 유지보수를 위해 거래 비활성화</p>
            </div>
            <div className="flex items-center gap-2">
              {dirty.has('maintenance_mode') && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 text-xs"
                  disabled={savingKey === 'maintenance_mode'}
                  onClick={() => saveField('maintenance_mode')}
                >
                  {savingKey === 'maintenance_mode' ? (
                    <Loader2 className="mr-1 h-3 w-3 animate-spin" />
                  ) : (
                    <Save className="mr-1 h-3 w-3" />
                  )}
                  저장
                </Button>
              )}
              <Switch
                checked={config.maintenance_mode}
                onCheckedChange={(checked) => {
                  if (checked && !confirm('유지보수 모드 활성화 시 모든 거래가 중지됩니다. 계속하시겠습니까?')) return
                  updateField('maintenance_mode', checked)
                }}
              />
            </div>
          </div>
          {config.maintenance_mode && (
            <div className="mt-3 flex items-center gap-2 text-xs text-red-600 dark:text-red-400">
              <AlertCircle className="h-3.5 w-3.5" />
              유지보수 모드가 활성화되면 모든 거래가 중지됩니다
            </div>
          )}
        </div>

        {/* Save All Button */}
        <Button
          onClick={saveAll}
          disabled={dirty.size === 0 || savingKey !== null}
          className="w-full"
        >
          {savingKey !== null ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              적용 중...
            </>
          ) : dirty.size > 0 ? (
            `변경사항 ${dirty.size}개 모두 적용`
          ) : (
            '변경사항 없음'
          )}
        </Button>
      </CardContent>
    </Card>
  )
}
