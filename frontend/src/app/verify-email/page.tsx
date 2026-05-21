'use client'

import { useState, useEffect, useCallback, Suspense } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { authApi, AuthError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { TrendingUp, Loader2, AlertCircle, CheckCircle2, Mail, ArrowLeft } from 'lucide-react'
import { toast } from 'react-hot-toast'

/**
 * 이메일 인증 페이지
 * API: POST /api/v1/auth/verify-email
 *
 * 회원가입 후 이메일의 인증 링크를 통해 접근합니다.
 * URL의 ?token= 파라미터로 인증 토큰을 받아 자동으로 인증을 진행합니다.
 */
export default function VerifyEmailPage() {
  return (
    <Suspense fallback={<div className="flex items-center justify-center min-h-[50vh]"><Loader2 className="h-8 w-8 animate-spin" /></div>}>
      <VerifyEmailContent />
    </Suspense>
  )
}

function VerifyEmailContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const token = searchParams.get('token')

  const [status, setStatus] = useState<'loading' | 'success' | 'error' | 'no-token'>('loading')
  const [errorMessage, setErrorMessage] = useState<string>('')
  const [resendEmail, setResendEmail] = useState('')
  const [resending, setResending] = useState(false)

  const verifyToken = useCallback(async () => {
    if (!token) {
      setStatus('no-token')
      return
    }

    try {
      await authApi.verifyEmail(token)
      setStatus('success')
      toast.success('이메일 인증이 완료되었습니다!', { icon: '🎉', duration: 3000 })

      // Redirect to login after 3 seconds
      setTimeout(() => {
        router.push('/login')
      }, 3000)
    } catch (err) {
      setStatus('error')
      if (err instanceof AuthError) {
        setErrorMessage(err.message)
      } else {
        setErrorMessage('이메일 인증 중 오류가 발생했습니다')
      }
    }
  }, [token, router])

  useEffect(() => {
    verifyToken()
  }, [verifyToken])

  const handleResend = async () => {
    if (!resendEmail.trim()) {
      toast.error('이메일 주소를 입력해주세요')
      return
    }

    setResending(true)
    try {
      await authApi.resendVerification(resendEmail)
      toast.success('인증 이메일이 재발송되었습니다', { icon: '📧', duration: 3000 })
    } catch (err) {
      toast.error('재발송 중 오류가 발생했습니다', { icon: '[WARN]' })
    } finally {
      setResending(false)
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
            <CardTitle className="text-2xl font-bold">이메일 인증</CardTitle>
            <CardDescription className="text-base mt-2">
              {status === 'loading' && '인증을 진행하고 있습니다...'}
              {status === 'success' && '인증이 완료되었습니다'}
              {status === 'error' && '인증에 실패했습니다'}
              {status === 'no-token' && '인증 토큰이 없습니다'}
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          {/* Loading state */}
          {status === 'loading' && (
            <div className="flex flex-col items-center gap-4 py-8">
              <Loader2 className="h-12 w-12 animate-spin text-primary" />
              <p className="text-sm text-muted-foreground">이메일 인증을 처리하고 있습니다...</p>
            </div>
          )}

          {/* Success state */}
          {status === 'success' && (
            <div className="space-y-6">
              <div className="flex flex-col items-center gap-4 py-4">
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-green-100 dark:bg-green-900/30">
                  <CheckCircle2 className="h-7 w-7 text-green-600 dark:text-green-400" />
                </div>
                <div className="text-center space-y-2">
                  <p className="font-semibold text-lg">이메일 인증 완료!</p>
                  <p className="text-sm text-muted-foreground">
                    축하합니다! 이메일 인증이 성공적으로 완료되었습니다.<br />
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
          )}

          {/* Error state */}
          {(status === 'error' || status === 'no-token') && (
            <div className="space-y-6">
              <div className="flex items-center gap-2 p-3 bg-destructive/10 text-destructive rounded-lg border border-destructive/20">
                <AlertCircle className="h-5 w-5 flex-shrink-0" />
                <p className="text-sm font-medium">
                  {status === 'no-token'
                    ? '유효하지 않은 인증 링크입니다. 인증 이메일을 다시 요청해주세요.'
                    : errorMessage}
                </p>
              </div>

              <div className="space-y-3">
                <p className="text-sm font-medium text-center text-muted-foreground">
                  인증 이메일 재발송
                </p>
                <input
                  type="email"
                  value={resendEmail}
                  onChange={(e) => setResendEmail(e.target.value)}
                  className="w-full px-4 py-2.5 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary transition-all"
                  placeholder="가입한 이메일 주소"
                  aria-label="이메일 주소"
                  disabled={resending}
                  autoComplete="email"
                />
                <Button
                  onClick={handleResend}
                  disabled={resending}
                  className="w-full"
                  variant="outline"
                >
                  {resending ? (
                    <>
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      발송 중...
                    </>
                  ) : (
                    <>
                      <Mail className="mr-2 h-4 w-4" />
                      인증 이메일 재발송
                    </>
                  )}
                </Button>
              </div>
            </div>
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
