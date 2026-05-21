'use client';

import { useState, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { TrendingUp, Loader2, AlertCircle, CheckCircle2, XCircle } from 'lucide-react';
import toast from 'react-hot-toast';

import { authApi } from '@/lib/api';

/**
 * Password strength evaluator
 * Returns 0-4 score and descriptive label/color
 */
function evaluatePasswordStrength(password: string): {
  score: number;
  label: string;
  color: string;
  checks: { label: string; passed: boolean }[];
} {
  const checks = [
    { label: '8자 이상', passed: password.length >= 8 },
    { label: '대문자 포함', passed: /[A-Z]/.test(password) },
    { label: '소문자 포함', passed: /[a-z]/.test(password) },
    { label: '숫자 포함', passed: /[0-9]/.test(password) },
    { label: '특수문자 포함', passed: /[^A-Za-z0-9]/.test(password) },
  ];

  const score = checks.filter((c) => c.passed).length;

  const labels: Record<number, { label: string; color: string }> = {
    0: { label: '', color: '' },
    1: { label: '매우 약함', color: 'bg-red-500' },
    2: { label: '약함', color: 'bg-orange-500' },
    3: { label: '보통', color: 'bg-yellow-500' },
    4: { label: '강함', color: 'bg-blue-500' },
    5: { label: '매우 강함', color: 'bg-green-500' },
  };

  const { label, color } = labels[score] || labels[0];
  return { score, label, color, checks };
}

export default function RegisterPage() {
  const router = useRouter();
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [agreedTerms, setAgreedTerms] = useState(false);

  const passwordStrength = useMemo(() => evaluatePasswordStrength(password), [password]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    // Client-side validation
    if (password !== confirmPassword) {
      setError('비밀번호가 일치하지 않습니다.');
      return;
    }
    if (!agreedTerms) {
      setError('이용 약관에 동의해주세요.');
      return;
    }

    if (password.length < 8) {
      setError('비밀번호는 최소 8자 이상이어야 합니다.');
      return;
    }

    if (username.length < 3) {
      setError('사용자명은 최소 3자 이상이어야 합니다.');
      return;
    }

    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!emailRegex.test(email)) {
      setError('올바른 이메일 주소를 입력해주세요.');
      return;
    }

    setLoading(true);

    try {
      await authApi.register({
        username,
        email,
        password,
        full_name: fullName || undefined,
      });

      toast.success('회원가입이 완료되었습니다! 이메일 인증 후 로그인해주세요.', {
        icon: '🎉',
        duration: 4000,
      });
      router.push('/login');
    } catch (err) {
      const message = err instanceof Error ? err.message : '회원가입에 실패했습니다.';
      setError(message);
      toast.error(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full" data-testid="register-page">
      <Card className="w-full shadow-2xl border-0 bg-card/80 backdrop-blur-sm">
        <CardHeader className="text-center space-y-2">
          <div className="flex justify-center mb-2">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-lg">
              <TrendingUp className="h-8 w-8" />
            </div>
          </div>
          <CardTitle className="text-2xl font-bold">
            계정 생성
          </CardTitle>
          <CardDescription>
            트레이딩 플랫폼 회원가입
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4" data-testid="register-form">
            {error && (
              <div className="flex items-center gap-2 p-3 bg-destructive/10 border border-destructive/20 rounded-lg text-destructive text-sm" role="alert" aria-live="assertive">
                <AlertCircle className="h-4 w-4 flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="space-y-2">
              <label
                htmlFor="username"
                className="text-sm font-medium text-foreground"
              >
                사용자명
              </label>
              <input
                id="username"
                type="text"
                data-testid="username-input"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="사용자명 (3자 이상)"
                required
                minLength={3}
                maxLength={50}
                disabled={loading}
                autoComplete="username"
                className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-foreground placeholder-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              />
            </div>

            <div className="space-y-2">
              <label
                htmlFor="email"
                className="text-sm font-medium text-foreground"
              >
                이메일
              </label>
              <input
                id="email"
                type="email"
                data-testid="email-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="email@example.com"
                required
                disabled={loading}
                autoComplete="email"
                className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-foreground placeholder-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              />
            </div>

            <div className="space-y-2">
              <label
                htmlFor="fullName"
                className="text-sm font-medium text-foreground"
              >
                이름 (선택)
              </label>
              <input
                id="fullName"
                type="text"
                data-testid="fullname-input"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="홍길동"
                disabled={loading}
                autoComplete="name"
                className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-foreground placeholder-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              />
            </div>

            <div className="space-y-2">
              <label
                htmlFor="password"
                className="text-sm font-medium text-foreground"
              >
                비밀번호
              </label>
              <input
                id="password"
                type="password"
                data-testid="password-input"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="비밀번호 (8자 이상)"
                required
                minLength={8}
                disabled={loading}
                autoComplete="new-password"
                className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-foreground placeholder-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              />
              {/* Password Strength Indicator */}
              {password.length > 0 && (
                <div className="space-y-2 mt-2">
                  {/* Strength Bar */}
                  <div className="flex gap-1">
                    {[1, 2, 3, 4, 5].map((level) => (
                      <div
                        key={level}
                        className={`h-1.5 flex-1 rounded-full transition-colors ${
                          level <= passwordStrength.score
                            ? passwordStrength.color
                            : 'bg-muted'
                        }`}
                      />
                    ))}
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-xs text-muted-foreground">
                      비밀번호 강도: <span className="font-medium">{passwordStrength.label}</span>
                    </span>
                  </div>
                  {/* Checklist */}
                  <div className="grid grid-cols-2 gap-1">
                    {passwordStrength.checks.map((check) => (
                      <div key={check.label} className="flex items-center gap-1">
                        {check.passed ? (
                          <CheckCircle2 className="h-3 w-3 text-green-500" />
                        ) : (
                          <XCircle className="h-3 w-3 text-muted-foreground/50" />
                        )}
                        <span
                          className={`text-xs ${
                            check.passed ? 'text-green-600 dark:text-green-400' : 'text-muted-foreground/50'
                          }`}
                        >
                          {check.label}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <label
                htmlFor="confirmPassword"
                className="text-sm font-medium text-foreground"
              >
                비밀번호 확인
              </label>
              <input
                id="confirmPassword"
                type="password"
                data-testid="confirm-password-input"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="비밀번호 재입력"
                required
                minLength={8}
                disabled={loading}
                autoComplete="new-password"
                className="w-full px-3 py-2 bg-muted/50 border border-border rounded-lg text-foreground placeholder-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              />
              {/* Real-time password mismatch indicator */}
              {confirmPassword.length > 0 && password !== confirmPassword && (
                <p className="text-xs text-destructive mt-1 flex items-center gap-1">
                  <XCircle className="h-3 w-3" />
                  비밀번호가 일치하지 않습니다
                </p>
              )}
              {confirmPassword.length > 0 && password === confirmPassword && (
                <p className="text-xs text-green-600 dark:text-green-400 mt-1 flex items-center gap-1">
                  <CheckCircle2 className="h-3 w-3" />
                  비밀번호가 일치합니다
                </p>
              )}
            </div>

            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={agreedTerms}
                onChange={(e) => setAgreedTerms(e.target.checked)}
                className="rounded border-border"
                data-testid="agree-terms-checkbox"
              />
              <span className="text-muted-foreground">
                이용 약관 및 개인정보 처리방침에 동의합니다
              </span>
            </label>

            <Button
              type="submit"
              disabled={loading || !agreedTerms}
              data-testid="register-button"
              aria-label="회원가입"
              className="w-full font-medium py-2.5 rounded-lg transition-colors"
            >
              {loading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  가입 중...
                </>
              ) : (
                '회원가입'
              )}
            </Button>

            <div className="text-center text-sm text-muted-foreground">
              이미 계정이 있으신가요?{' '}
              <Link
                href="/login"
                className="text-primary hover:text-primary/80 font-medium"
                data-testid="login-link"
              >
                로그인
              </Link>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
