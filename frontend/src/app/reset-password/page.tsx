'use client'

import { useState, useEffect } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { authApi, AuthError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { TrendingUp, Loader2, AlertCircle, Lock, ArrowLeft, CheckCircle2 } from 'lucide-react'
import { toast } from 'react-hot-toast'

/**
 * 비밀번호 재설정 페이지
 * API: POST /api/v1/auth/reset-password
 *
 * 이메일의 재설정 링크를 통해 접근합니다.
 * URL의 ?token= 파라미터로 재설정 토큰을 받습니다.
 */
export default function ResetPasswordPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const token = searchParams.get('token')

  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  useEffect(() => {
    if (!token) {
      setError('유효하지 않은 재설정 링크입니다. 비밀번호 찾기를 다시 요청해주세요.')
    }
  }, [token])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!token) {
      setError('유효하지 않은 재설정 링크입니다')
      return
    }

    if (!newPassword) {
      setError('새 비밀번호를 입력해주세요')
      return
    }

    if (newPassword.length < 8) {
      setError('비밀번호는 최소 8자 이상이어야 합니다')
      return
    }

    if (newPassword !== confirmPassword) {
      setError('비밀번호가 일치하지 않습니다')
      return
    }

    setLoading(true)

    try {
      await authApi.resetPassword(token, newPassword)
      setSuccess(true)
      toast.success('비밀번호가 변경되었습니다!', { icon: '🎉', duration: 3000 })

      // Redirect to login after 3 seconds
      setTimeout(() => {
        router.push('/login')
      }, 3000)
    } catch (err) {
      if (err instanceof AuthError) {
        setError(err.message)
        toast.error(err.message, { icon: '[WARN]' })
      } else {
        const errorMsg = '비밀번호 재설정 중 오류가 발생했습니다'
        setError(errorMsg)
        toast.error(errorMsg, { icon: '[WARN]' })
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="w-full">
      <Card className="w-full shadow-2xl border-0 bg-card/80 backdrop-blur-sm">
        <CardHeader className="space-y-4 text-center pb-2">
          <div className="flex justify-center">
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-lg">
              <TrendingUp className="h-9 w-9" />
            </div>
          </div>
          <div>
            <CardTitle className="text-2xl font-bold">비밀번호 재설정</CardTitle>
            <CardDescription className="text-base mt-2">
              새로운 비밀번호를 입력해주세요
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          {success ? (
            <div className="space-y-6">
              <div className="flex flex-col items-center gap-4 py-4">
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-green-100 dark:bg-green-900/30">
                  <CheckCircle2 className="h-7 w-7 text-green-600 dark:text-green-400" />
                </div>
                <div className="text-center space-y-2">
                  <p className="font-semibold text-lg">비밀번호 변경 완료</p>
                  <p className="text-sm text-muted-foreground">
                    새 비밀번호로 로그인해주세요.<br />
                    잠시 후 로그인 페이지로 이동합니다...
                  </p>
                </div>
              </div>

              <Link href="/login" className="block">
                <Button variant="outline" className="w-full">
                  <ArrowLeft className="mr-2 h-4 w-4" />
                  지금 로그인하기
                </Button>
              </Link>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-2">
                  새 비밀번호
                </label>
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full px-4 py-2.5 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary transition-all"
                  placeholder="최소 8자 이상"
                  aria-label="새 비밀번호"
                  disabled={loading || !token}
                  autoComplete="new-password"
                  minLength={8}
                  autoFocus
                />
              </div>

              <div>
                <label className="block text-sm font-medium mb-2">
                  비밀번호 확인
                </label>
                <input
                  type="password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="w-full px-4 py-2.5 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary transition-all"
                  placeholder="비밀번호 재입력"
                  aria-label="비밀번호 확인"
                  disabled={loading || !token}
                  autoComplete="new-password"
                  minLength={8}
                />
              </div>

              {error && (
                <div className="flex items-center gap-2 p-3 bg-destructive/10 text-destructive rounded-lg border border-destructive/20">
                  <AlertCircle className="h-5 w-5 flex-shrink-0" />
                  <p className="text-sm font-medium">{error}</p>
                </div>
              )}

              <Button
                type="submit"
                disabled={loading || !token}
                className="w-full py-2.5 text-base font-semibold"
                size="lg"
                aria-label="비밀번호 변경"
              >
                {loading ? (
                  <>
                    <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                    변경 중...
                  </>
                ) : (
                  <>
                    <Lock className="mr-2 h-5 w-5" />
                    비밀번호 변경
                  </>
                )}
              </Button>
            </form>
          )}

          <div className="mt-4 text-center">
            <Link
              href="/login"
              className="inline-flex items-center text-sm text-primary hover:underline font-medium"
            >
              <ArrowLeft className="mr-1 h-4 w-4" />
              로그인으로 돌아가기
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
