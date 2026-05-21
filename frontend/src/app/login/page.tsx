'use client'

import { useState, useEffect } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { authApi, AuthError } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { TrendingUp, Loader2, AlertCircle, Eye, EyeOff } from 'lucide-react'
import { toast } from 'react-hot-toast'

/**
 * 로그인 페이지
 * API: POST /api/v1/auth/token, /api/v1/auth/login
 * 
 * 기본 테스트 계정:
 * - admin / admin123 (ADMIN 권한)
 * - trader / trader123 (TRADE 권한)
 * - viewer / viewer123 (READ 권한)
 */
export default function LoginPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const rawRedirect = searchParams.get('redirect') || ''
  // Only allow relative paths starting with / (prevent open redirect via //evil.com or https://...)
  const explicitRedirect = rawRedirect.startsWith('/') && !rawRedirect.startsWith('//') ? rawRedirect : ''
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showPassword, setShowPassword] = useState(false)
  const { setUser, user } = useAuthStore()

  /**
   * Role-based default landing page:
   *   admin -> /settings (시스템 관리)
   *   trade -> /terminal (트레이딩)
   *   read  -> /dashboard (조회)
   */
  const getDefaultRoute = (scopes: string[]): string => {
    if (scopes.includes('admin')) return '/settings'
    if (scopes.includes('trade')) return '/terminal'
    return '/dashboard'
  }

  // 이미 로그인된 상태로 /login 진입 시 역할 기반 기본 페이지로 리다이렉트.
  // 새 로그인 직후의 setUser 호출 때문에 트리거되어 역할 기반 라우팅을 덮어쓰지
  // 않도록, 로그인 핸들러 내부에서는 router.push를 직접 수행하고 여기서는
  // 마운트 시점의 사용자만 처리한다.
  useEffect(() => {
    if (user && !loading) {
      const targetRoute = explicitRedirect || getDefaultRoute(user.scopes || [])
      router.replace(targetRoute)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (!username.trim()) {
      setError('사용자명을 입력해주세요')
      return
    }
    if (!password) {
      setError('비밀번호를 입력해주세요')
      return
    }

    setLoading(true)

    try {
      const response = await authApi.login({ username, password })
      
      toast.success('로그인 성공!', {
        icon: '🎉',
        duration: 2000,
      })
      
      if (process.env.NODE_ENV === 'development') {
        console.log('[OK] Login successful:', {
          access_token: response.access_token.substring(0, 20) + '...',
          expires_in: response.expires_in,
        })
      }

      // Hydrate auth store with user info
      try {
        const user = await authApi.getCurrentUser()
        setUser(user)
        
        // Role-based redirect: explicit redirect takes priority, else role-based default
        const targetRoute = explicitRedirect || getDefaultRoute(user.scopes || [])
        router.push(targetRoute)
      } catch {
        // Fallback if getCurrentUser fails
        router.push(explicitRedirect || '/dashboard')
      }
    } catch (err) {
      if (err instanceof AuthError) {
        setError(err.message)
        toast.error(err.message, { icon: '🚫' })
      } else {
        const errorMsg = '로그인 중 오류가 발생했습니다.'
        setError(errorMsg)
        toast.error(errorMsg, { icon: '[WARN]' })
      }
      if (process.env.NODE_ENV !== 'production') console.error('Login error:', err)
    } finally {
      setLoading(false)
    }
  }

  const quickLogin = (user: string, pass: string, role: string) => {
    setUsername(user)
    setPassword(pass)
    toast(`${role} 계정 선택됨`, { icon: '👤' })
  }

  return (
    <div className="w-full" data-testid="login-page">
      <Card className="w-full shadow-2xl border-0 bg-card/80 backdrop-blur-sm">
        <CardHeader className="space-y-4 text-center pb-2">
          <div className="flex justify-center">
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-lg">
              <TrendingUp className="h-9 w-9" />
            </div>
          </div>
          <div>
            <CardTitle className="text-3xl font-bold">TradePro</CardTitle>
            <CardDescription className="text-base mt-2">
              트레이딩 플랫폼
            </CardDescription>
          </div>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleLogin} className="space-y-4" data-testid="login-form">
            <div>
              <label htmlFor="login-username" className="block text-sm font-medium mb-2">
                이메일/사용자명
              </label>
              <input
                id="login-username"
                data-testid="login-username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full px-4 py-2.5 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary transition-all"
                placeholder="사용자명 입력"
                aria-label="사용자명"
                disabled={loading}
                autoComplete="username"
              />
            </div>

            <div>
              <label htmlFor="login-password" className="block text-sm font-medium mb-2">
                비밀번호
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  data-testid="login-password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full px-4 py-2.5 border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary transition-all pr-10"
                  placeholder="비밀번호 입력"
                  aria-label="비밀번호"
                  disabled={loading}
                  autoComplete="current-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground transition-colors"
                  aria-label={showPassword ? '비밀번호 숨기기' : '비밀번호 보기'}
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {error && (
              <div className="flex items-center gap-2 p-3 bg-destructive/10 text-destructive rounded-lg border border-destructive/20" role="alert" aria-live="assertive">
                <AlertCircle className="h-5 w-5 flex-shrink-0" />
                <p className="text-sm font-medium">{error}</p>
              </div>
            )}

            <div className="flex justify-end">
              <Link
                href="/forgot-password"
                className="text-sm text-primary hover:underline font-medium"
                data-testid="forgot-password-link"
              >
                비밀번호를 잊으셨나요?
              </Link>
            </div>

            <Button
              data-testid="login-submit"
              type="submit"
              disabled={loading}
              className="w-full py-2.5 text-base font-semibold"
              size="lg"
              aria-label="로그인"
            >
              {loading ? (
                <>
                  <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                  로그인 중...
                </>
              ) : (
                '로그인'
              )}
            </Button>
          </form>

          {process.env.NODE_ENV === 'development' && (
          <div className="mt-6 pt-6 border-t">
            <p className="text-sm font-semibold text-muted-foreground mb-3 text-center">
              빠른 테스트 계정
            </p>
            <div className="grid grid-cols-3 gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => quickLogin('admin', 'admin123', 'Admin')}
                disabled={loading}
                className="text-xs"
                data-testid="quick-login-admin"
              >
                Admin
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => quickLogin('trader', 'trader123', 'Trader')}
                disabled={loading}
                className="text-xs"
                data-testid="quick-login-trader"
              >
                Trader
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => quickLogin('viewer', 'viewer123', 'Viewer')}
                disabled={loading}
                className="text-xs"
                data-testid="quick-login-viewer"
              >
                Viewer
              </Button>
            </div>
          </div>
          )}

          <div className="mt-4 text-xs text-center text-muted-foreground">
            <p>로그인하면 서비스 이용 약관에 동의하는 것으로 간주합니다</p>
            <p className="mt-2">
              계정이 없으신가요?{' '}
              <Link href="/register" className="text-primary hover:underline font-medium" data-testid="register-link">
                회원가입
              </Link>
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
