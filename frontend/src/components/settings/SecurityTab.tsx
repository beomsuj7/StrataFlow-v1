'use client'

import { useState, useCallback, useEffect } from 'react'
import { authApi } from '@/lib/api'
import { useUserPreferences, useUpdatePreferences } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Key, Loader2, AlertCircle, RefreshCw } from 'lucide-react'
import { toast } from 'react-hot-toast'

/**
 * 보안 설정 탭
 * - 세션 시간 초과 설정
 * - 비밀번호 변경
 */
export default function SecurityTab() {
  const prefsQuery = useUserPreferences()
  const updatePrefsMutation = useUpdatePreferences({
    onSuccess: () => toast.success('설정 저장됨', { icon: '[OK]' }),
    onError: () => toast.error('설정 저장 실패', { icon: '[FAIL]' }),
  })

  const [security, setSecurity] = useState({
    twoFactorAuth: false,
    sessionTimeout: 30,
  })
  const [passwordForm, setPasswordForm] = useState({ current: '', newPw: '', confirm: '' })
  const [changingPassword, setChangingPassword] = useState(false)

  useEffect(() => {
    if (prefsQuery.data) {
      const p = prefsQuery.data as Record<string, unknown>
      setSecurity({
        twoFactorAuth: (p.twoFactorAuth as boolean) ?? false,
        sessionTimeout: (p.sessionTimeout as number) ?? 30,
      })
    }
  }, [prefsQuery.data])

  const handleChangePassword = useCallback(async () => {
    if (!passwordForm.current || !passwordForm.newPw) {
      toast.error('모든 비밀번호 필드를 입력해주세요')
      return
    }
    if (passwordForm.newPw.length < 8) {
      toast.error('새 비밀번호는 최소 8자 이상이어야 합니다')
      return
    }
    if (passwordForm.newPw !== passwordForm.confirm) {
      toast.error('새 비밀번호가 일치하지 않습니다')
      return
    }
    setChangingPassword(true)
    try {
      await authApi.changePassword(passwordForm.current, passwordForm.newPw)
      toast.success('비밀번호가 변경되었습니다')
      setPasswordForm({ current: '', newPw: '', confirm: '' })
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : '비밀번호 변경 실패')
    } finally {
      setChangingPassword(false)
    }
  }, [passwordForm])

  const handleSaveSecurity = async () => {
    updatePrefsMutation.mutate({
      sessionTimeout: security.sessionTimeout,
    })
  }

  return (
    <div className="grid gap-6 max-w-2xl">
      {prefsQuery.isError && (
        <div className="flex items-center gap-3 p-3 rounded-lg border border-destructive/50 bg-destructive/5">
          <AlertCircle className="h-5 w-5 text-destructive shrink-0" />
          <div className="flex-1">
            <p className="text-sm font-medium text-destructive">보안 설정을 불러오지 못했습니다</p>
          </div>
          <button className="text-sm text-primary hover:underline" onClick={() => prefsQuery.refetch()}>재시도</button>
        </div>
      )}
      <Card>
        <CardHeader>
          <CardTitle>보안 설정</CardTitle>
          <CardDescription>
            계정 보안 및 인증을 관리하세요
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {prefsQuery.isLoading ? (
            <div className="space-y-4">
              {[1, 2, 3].map(i => <div key={i} className="h-10 bg-muted animate-pulse rounded" />)}
            </div>
          ) : (
            <>
          <div>
            <Label className="mb-2 block">
              세션 시간 초과 (분)
            </Label>
            <Input
              type="number"
              value={security.sessionTimeout}
              onChange={(e) => {
                const parsed = parseInt(e.target.value)
                const v = Number.isNaN(parsed) ? 30 : parsed
                setSecurity({ ...security, sessionTimeout: Math.min(120, Math.max(5, v)) })
              }}
              min={5}
              max={120}
              aria-label="세션 시간 초과 (분)"
            />
            <p className="text-xs text-muted-foreground mt-1">
              비활동 시 자동 로그아웃
            </p>
          </div>

          <Button
            onClick={handleSaveSecurity}
            disabled={updatePrefsMutation.isPending}
            className="w-full"
          >
            {updatePrefsMutation.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : null}
            {updatePrefsMutation.isPending ? '저장 중...' : '보안 설정 저장'}
          </Button>

          <div className="space-y-3 pt-2 border-t">
            <Label className="text-sm font-medium">비밀번호 변경</Label>
            <Input
              type="password"
              placeholder="현재 비밀번호"
              value={passwordForm.current}
              onChange={(e) => setPasswordForm({ ...passwordForm, current: e.target.value })}
            />
            <Input
              type="password"
              placeholder="새 비밀번호 (최소 8자)"
              value={passwordForm.newPw}
              onChange={(e) => setPasswordForm({ ...passwordForm, newPw: e.target.value })}
            />
            <Input
              type="password"
              placeholder="새 비밀번호 확인"
              value={passwordForm.confirm}
              onChange={(e) => setPasswordForm({ ...passwordForm, confirm: e.target.value })}
            />
            <Button
              className="w-full"
              onClick={handleChangePassword}
              disabled={changingPassword || !passwordForm.current || !passwordForm.newPw || !passwordForm.confirm}
            >
              {changingPassword ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Key className="mr-2 h-4 w-4" />
              )}
              {changingPassword ? '변경 중...' : '비밀번호 변경'}
            </Button>
          </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
