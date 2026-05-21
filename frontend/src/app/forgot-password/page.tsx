'use client'

import { useState } from 'react'
import Link from 'next/link'
import { authApi, AuthError } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { TrendingUp, Loader2, AlertCircle, Mail, ArrowLeft, CheckCircle2 } from 'lucide-react'
import { toast } from 'react-hot-toast'

/**
 * 비밀번호 찾기 페이지
 * API: POST /api/v1/auth/forgot-password
 *
 * 등록된 이메일을 입력하면 비밀번호 재설정 링크가 발송됩니다.
 * 보안을 위해 이메일 존재 여부와 관계없이 항상 성공 메시지를 반환합니다.
 */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitted, setSubmitted] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!email.trim()) {
      setError('이메일 주소를 입력해주세요')
      return
    }

    // Basic email validation
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setError('올바른 이메일 주소를 입력해주세요')
      return
    }

    setLoading(true)

    try {
      await authApi.forgotPassword(email)
    } catch {
      // Silently ignore errors -- always show success to prevent email enumeration
    } finally {
      setSubmitted(true)
      toast.success('이메일이 발송되었습니다', { icon: '📧', duration: 3000 })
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
            <CardTitle className="text-2xl font-bold">비밀번호 찾기</CardTitle>
            <CardDescription className="text-base mt-2">
              등록된 이메일로 재설정 링크를 보내드립니다
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          {submitted ? (
            <div className="space-y-6">
              <div className="flex flex-col items-center gap-4 py-4">
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-green-100 dark:bg-green-900/30">
                  <CheckCircle2 className="h-7 w-7 text-green-600 dark:text-green-400" />
                </div>
                <div className="text-center space-y-2">
                  <p className="font-semibold text-lg">이메일을 확인해주세요</p>
                  <p className="text-sm text-muted-foreground leading-relaxed">
                    <strong>{email}</strong> 주소로<br />
                    비밀번호 재설정 링크가 발송되었습니다.
                  </p>
                  <p className="text-xs text-muted-foreground mt-4">
                    이메일이 도착하지 않으면 스팸 폴더를 확인하거나<br />
                    잠시 후 다시 시도해주세요.
                  </p>
                </div>
              </div>

              <Button
                variant="outline"
                className="w-full"
                onClick={() => { setSubmitted(false); setEmail(''); }}
              >
                <Mail className="mr-2 h-4 w-4" />
                다른 이메일로 다시 요청
              </Button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-2">
                  이메일 주소
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full px-4 py-2.5 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary transition-all"
                  placeholder="example@email.com"
                  aria-label="이메일 주소"
                  disabled={loading}
                  autoComplete="email"
                  autoFocus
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
                disabled={loading}
                className="w-full py-2.5 text-base font-semibold"
                size="lg"
                aria-label="재설정 링크 발송"
              >
                {loading ? (
                  <>
                    <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                    발송 중...
                  </>
                ) : (
                  <>
                    <Mail className="mr-2 h-5 w-5" />
                    재설정 링크 발송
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
