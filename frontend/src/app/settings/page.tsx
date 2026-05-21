'use client'

import { useState, useEffect, useCallback, useMemo } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import dynamic from 'next/dynamic'
import { RequireScope } from '@/components/auth/RequireScope'
import { authApi } from '@/lib/api'
import {
  useUserProfile,
  useUserPreferences,
  useUpdateProfile,
  useUpdatePreferences,
  useNotificationSettings,
  useSendTelegramTest,
} from '@/lib/hooks/use-queries'
import { useUserSettingsStore } from '@/stores/user-settings-store'
import { useThemeStore } from '@/stores/theme-store'
import { cn } from '@/lib/utils'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Badge } from '@/components/ui/badge'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ThemeSettingsPanel } from '@/components/settings/ThemeSettingsPanel'
import {
  User,
  Bell,
  Shield,
  Palette,
  LogOut,
  AlertCircle,
  Loader2,
  Landmark,
  RefreshCw,
  Phone,
  ShieldCheck,
  Settings,
  Zap,
  Send,
  RotateCcw,
  Link2,
  CheckCircle2,
  XCircle,
  Bot,
  Terminal,
  BarChart3,
} from 'lucide-react'
import { toast } from 'react-hot-toast'

// Lazy-load absorbed sub-pages
const AlertsPage = dynamic(() => import('@/components/views/AlertsPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">알림 관리 로딩 중...</div> })
const NotificationsPage = dynamic(() => import('@/components/views/NotificationsPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">알림 센터 로딩 중...</div> })
const StatusPage = dynamic(() => import('@/components/views/StatusPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">시스템 상태 로딩 중...</div> })
const AdminPage = dynamic(() => import('@/components/views/AdminPage'), { loading: () => <div className="p-6 text-sm text-muted-foreground">관리자 로딩 중...</div> })
const KISIntegrationTab = dynamic(() => import('@/components/settings/KISIntegrationTab'), { loading: () => <div className="p-6 text-sm text-muted-foreground">KIS 연동 로딩 중...</div> })
const AIModelTab = dynamic(() => import('@/components/settings/AIModelTab'), { loading: () => <div className="p-6 text-sm text-muted-foreground">AI 모델 설정 로딩 중...</div> })
const SecurityTab = dynamic(() => import('@/components/settings/SecurityTab'), { loading: () => <div className="p-6 text-sm text-muted-foreground">보안 설정 로딩 중...</div> })
const LogViewerWidget = dynamic(() => import('@/components/system/LogViewerWidget'), { loading: () => <div className="p-6 text-sm text-muted-foreground">로그 뷰어 로딩 중...</div> })
const KibanaPanel = dynamic(() => import('@/components/system/KibanaPanel'), { loading: () => <div className="p-6 text-sm text-muted-foreground">Kibana 로딩 중...</div> })

// Sub-tab sets for grouped tabs
const ACCOUNT_SUBS = new Set(['profile', 'security'])
const NOTIFICATION_SUBS = new Set(['settings', 'price-alerts', 'notification-center'])
const INTEGRATION_SUBS = new Set(['kis', 'system-status', 'ai-model'])

/** Map legacy tab param to grouped tab + sub-tab */
function resolveInitialTab(raw: string | null = 'account') {
  const tab = raw ?? 'account'
  if (ACCOUNT_SUBS.has(tab)) return { primary: 'account', sub: tab }
  if (NOTIFICATION_SUBS.has(tab)) return { primary: 'notifications', sub: tab }
  if (tab === 'appearance') return { primary: 'appearance', sub: '' }
  if (INTEGRATION_SUBS.has(tab)) return { primary: 'integration', sub: tab }
  if (tab === 'admin') return { primary: 'admin', sub: '' }
  return { primary: 'account', sub: 'profile' }
}

function saveBtnLabel(isPending: boolean, isDirty: boolean, pendingText: string, dirtyText: string) {
  if (isPending) return pendingText
  if (isDirty) return dirtyText
  return '변경 없음'
}

function TelegramStatus({ data, isLoading, onTest, testPending }: Readonly<{
  data: { telegram_configured: boolean; telegram_chat_id: string | null } | undefined
  isLoading: boolean
  onTest: () => void
  testPending: boolean
}>) {
  if (isLoading) return <div className="h-10 bg-muted animate-pulse rounded" />
  if (!data) return <p className="text-sm text-muted-foreground">알림 설정을 불러올 수 없습니다</p>
  return (
    <>
      <div className="flex items-center justify-between">
        <span className="text-sm">연결 상태</span>
        {data.telegram_configured
          ? <Badge variant="secondary" className="gap-1"><CheckCircle2 className="h-3 w-3" />연결됨</Badge>
          : <Badge variant="outline" className="gap-1"><XCircle className="h-3 w-3" />미연결</Badge>}
      </div>
      {data.telegram_chat_id && (
        <div className="flex items-center justify-between">
          <span className="text-sm text-muted-foreground">Chat ID</span>
          <code className="text-xs bg-muted px-2 py-0.5 rounded">{data.telegram_chat_id}</code>
        </div>
      )}
      <Button
        variant="outline" size="sm" className="w-full"
        onClick={onTest}
        disabled={!data.telegram_configured || testPending}
      >
        {testPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Send className="mr-2 h-4 w-4" />}
        테스트 메시지 보내기
      </Button>
    </>
  )
}

export default function SettingsPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const resolved = resolveInitialTab(searchParams.get('tab'))

  const [accountSubTab, setAccountSubTab] = useState(resolved.primary === 'account' ? resolved.sub || 'profile' : 'profile')
  const [notifSubTab, setNotifSubTab] = useState(resolved.primary === 'notifications' ? resolved.sub || 'settings' : 'settings')
  const [integrationSubTab, setIntegrationSubTab] = useState(resolved.primary === 'integration' ? resolved.sub || 'kis' : 'kis')

  const handleTabChange = useCallback((tab: string) => {
    router.replace(`/settings?tab=${tab}`, { scroll: false })
  }, [router])

  // React Query hooks
  const profileQuery = useUserProfile()
  const prefsQuery = useUserPreferences()
  const notifSettingsQuery = useNotificationSettings()
  const sendTelegramTest = useSendTelegramTest()
  const updateProfileMutation = useUpdateProfile({
    onSuccess: () => toast.success('프로필 저장됨', { icon: '[OK]' }),
    onError: () => toast.error('프로필 저장 실패', { icon: '[FAIL]' }),
  })
  const updatePrefsMutation = useUpdatePreferences({
    onSuccess: () => toast.success('설정 저장됨', { icon: '[OK]' }),
    onError: () => toast.error('설정 저장 실패', { icon: '[FAIL]' }),
  })

  // Zustand stores
  const tradingSettings = useUserSettingsStore()
  const themeStore = useThemeStore()

  // Local form state
  const [profile, setProfile] = useState({ email: '', full_name: '', phone: '', username: '' })
  const [notifications, setNotifications] = useState({
    orderExecuted: true,
    priceAlerts: true,
    newsAlerts: false,
    systemAlerts: true,
  })
  // Original values to detect dirty state
  const [origProfile, setOrigProfile] = useState({ email: '', full_name: '', phone: '' })
  const [origNotifications, setOrigNotifications] = useState({
    orderExecuted: true,
    priceAlerts: true,
    newsAlerts: false,
    systemAlerts: true,
  })

  // Sync query data -> local state
  useEffect(() => {
    if (profileQuery.data) {
      const d = profileQuery.data
      const p = { email: d.email || '', full_name: d.full_name || '', phone: d.phone || '', username: d.username || '' }
      setProfile(p)
      setOrigProfile({ email: p.email, full_name: p.full_name, phone: p.phone })
    }
  }, [profileQuery.data])

  useEffect(() => {
    if (prefsQuery.data) {
      const p = prefsQuery.data as Record<string, unknown>
      const n = {
        orderExecuted: (p.notifyOnOrderFill as boolean) ?? true,
        priceAlerts: (p.notifyOnPriceAlert as boolean) ?? true,
        newsAlerts: (p.notifyOnNews as boolean) ?? false,
        systemAlerts: (p.enableNotifications as boolean) ?? true,
      }
      setNotifications(n)
      setOrigNotifications(n)
    }
  }, [prefsQuery.data])

  // Dirty state detection
  const profileDirty = useMemo(() =>
    profile.email !== origProfile.email ||
    profile.full_name !== origProfile.full_name ||
    profile.phone !== origProfile.phone,
    [profile, origProfile])

  const notifDirty = useMemo(() =>
    notifications.orderExecuted !== origNotifications.orderExecuted ||
    notifications.priceAlerts !== origNotifications.priceAlerts ||
    notifications.newsAlerts !== origNotifications.newsAlerts ||
    notifications.systemAlerts !== origNotifications.systemAlerts,
    [notifications, origNotifications])

  const profileLoading = profileQuery.isLoading || prefsQuery.isLoading
  const profileError = profileQuery.isError || prefsQuery.isError
  const profileDataLoaded = !!profileQuery.data

  const [loggingOut, setLoggingOut] = useState(false)

  const handleSaveProfile = () => {
    if (profile.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(profile.email)) {
      toast.error('올바른 이메일 형식을 입력해주세요', { icon: '[WARN]' })
      return
    }
    updateProfileMutation.mutate({
      email: profile.email || undefined,
      full_name: profile.full_name || undefined,
      phone: profile.phone || undefined,
    })
  }

  const handleSaveNotifications = () => {
    updatePrefsMutation.mutate({
      notifyOnOrderFill: notifications.orderExecuted,
      notifyOnPriceAlert: notifications.priceAlerts,
      notifyOnNews: notifications.newsAlerts,
      enableNotifications: notifications.systemAlerts,
    })
  }

  const handleLogout = async () => {
    setLoggingOut(true)
    try {
      await authApi.logout()
      toast.success('로그아웃되었습니다')
      router.push('/login')
    } catch {
      toast.error('로그아웃 실패')
    } finally {
      setLoggingOut(false)
    }
  }

  const handleLogoutAll = async () => {
    setLoggingOut(true)
    try {
      await authApi.logoutAll()
      toast.success('모든 세션이 로그아웃되었습니다')
      router.push('/login')
    } catch {
      toast.error('모든 세션 로그아웃 실패')
    } finally {
      setLoggingOut(false)
    }
  }

  const handleResetDefaults = () => {
    if (globalThis.window !== undefined && globalThis.confirm('모든 설정을 기본값으로 초기화하시겠습니까?\n이 작업은 되돌릴 수 없습니다.')) {
      tradingSettings.resetToDefaults()
      toast.success('설정이 기본값으로 초기화되었습니다')
    }
  }

  const handleSendTelegramTest = () => {
    sendTelegramTest.mutate(undefined, {
      onSuccess: (res) => {
        if (res.success) toast.success('텔레그램 테스트 메시지 발송 성공')
        else toast.error(res.error ?? '텔레그램 테스트 실패')
      },
      onError: () => toast.error('텔레그램 테스트 발송 실패'),
    })
  }

  // Profile avatar initials
  const initials = useMemo(() => {
    const name = profileQuery.data?.full_name || profileQuery.data?.username || '?'
    return name.slice(0, 2).toUpperCase()
  }, [profileQuery.data])

  const themeLabelMap: Record<string, string> = { dark: '다크', light: '라이트', bloomberg: 'Bloomberg' }
  const themeLabel = themeLabelMap[themeStore.theme] ?? themeStore.theme

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="settings-page">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <Settings className="h-5 w-5 sm:h-6 sm:w-6" />
            설정
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            계정 설정 및 환경설정을 관리하세요
          </p>
        </div>
        <Button variant="ghost" size="sm" className="text-destructive" onClick={handleResetDefaults}>
          <RotateCcw className="mr-1 h-3.5 w-3.5" />
          초기화
        </Button>
      </div>

      {/* #7 Quick Settings Summary */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 rounded-lg bg-muted/50 text-center">
          <User className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
          <p className="text-xs text-muted-foreground">계정</p>
          <p className="text-sm font-bold truncate">{profileQuery.data?.username || '--'}</p>
          {profileQuery.data?.is_verified && (
            <Badge variant="secondary" className="text-[10px] mt-1">인증됨</Badge>
          )}
        </div>
        <div className="p-3 rounded-lg bg-muted/50 text-center">
          <Zap className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
          <p className="text-xs text-muted-foreground">원클릭</p>
          <p className={cn('text-sm font-bold', tradingSettings.oneClickTrading ? 'text-red-500' : 'text-green-500')}>
            {tradingSettings.oneClickTrading ? 'ON' : 'OFF'}
          </p>
        </div>
        <div className="p-3 rounded-lg bg-muted/50 text-center">
          <Bell className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
          <p className="text-xs text-muted-foreground">알림</p>
          <p className="text-sm font-bold">{tradingSettings.enableNotifications ? '활성' : '비활성'}</p>
        </div>
        <div className="p-3 rounded-lg bg-muted/50 text-center">
          <Palette className="h-4 w-4 mx-auto text-muted-foreground mb-1" />
          <p className="text-xs text-muted-foreground">테마</p>
          <p className="text-sm font-bold">{themeLabel}</p>
        </div>
      </div>

      {/* Error Banner */}
      {profileError && (
        <Card className="border-destructive/50 bg-destructive/5">
          <CardContent className="flex items-center gap-3 py-3">
            <AlertCircle className="h-5 w-5 text-destructive shrink-0" />
            <div className="flex-1">
              <p className="text-sm font-medium text-destructive">설정을 불러올 수 없습니다</p>
              <p className="text-xs text-muted-foreground">서버에 연결할 수 없습니다.</p>
            </div>
            <Button variant="outline" size="sm" onClick={() => { profileQuery.refetch(); prefsQuery.refetch() }}>
              <RefreshCw className="mr-1 h-3 w-3" />
              재시도
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Loading */}
      {profileLoading && (
        <Card>
          <CardContent className="flex items-center justify-center gap-2 py-8">
            <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" />
            <p className="text-sm text-muted-foreground">설정을 불러오는 중...</p>
          </CardContent>
        </Card>
      )}

      {/* #1 Grouped Tabs (9→4+admin) */}
      <Tabs defaultValue={resolved.primary} onValueChange={handleTabChange} className="space-y-4 sm:space-y-6" data-testid="settings-tabs">
        <TabsList className="w-full max-w-3xl flex overflow-x-auto overflow-y-hidden scrollbar-thin gap-0.5 sm:gap-1">
          <TabsTrigger value="account" className="shrink-0 text-xs sm:text-sm gap-1 px-3 sm:px-4">
            <User className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            계정
          </TabsTrigger>
          <TabsTrigger value="notifications" className="shrink-0 text-xs sm:text-sm gap-1 px-3 sm:px-4">
            <Bell className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            알림
          </TabsTrigger>
          <TabsTrigger value="appearance" className="shrink-0 text-xs sm:text-sm gap-1 px-3 sm:px-4">
            <Palette className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            외관
          </TabsTrigger>
          <TabsTrigger value="integration" className="shrink-0 text-xs sm:text-sm gap-1 px-3 sm:px-4">
            <Link2 className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
            연동
          </TabsTrigger>
          <RequireScope scope="admin" silent>
            <TabsTrigger value="admin" className="shrink-0 text-xs sm:text-sm gap-1 px-3 sm:px-4">
              <ShieldCheck className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              관리자
            </TabsTrigger>
          </RequireScope>
        </TabsList>

        {/* ═══ Account Tab (profile + security) ═══ */}
        <TabsContent value="account" className="mt-0 space-y-4">
          <div className="flex gap-1 flex-wrap">
            {[
              { key: 'profile', label: '프로필', icon: User },
              { key: 'security', label: '보안', icon: Shield },
              { key: 'trading', label: '거래설정', icon: Zap },
            ].map(({ key, label, icon: Icon }) => (
              <Button
                key={key}
                variant={accountSubTab === key ? 'default' : 'ghost'}
                size="sm"
                onClick={() => setAccountSubTab(key)}
              >
                <Icon className="mr-1 h-3.5 w-3.5" />{label}
              </Button>
            ))}
          </div>

          {/* Profile sub-tab */}
          {accountSubTab === 'profile' && (
            <div className="grid gap-4 sm:gap-6 max-w-2xl">
              {/* #3 Profile Card with Avatar & Meta */}
              {profileQuery.data && (
                <Card>
                  <CardContent className="flex items-center gap-4 p-4 sm:p-6">
                    <div className="h-14 w-14 rounded-full bg-primary/10 flex items-center justify-center text-primary font-bold text-lg shrink-0">
                      {initials}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="font-semibold truncate">{profileQuery.data.full_name || profileQuery.data.username}</p>
                      <p className="text-xs text-muted-foreground truncate">{profileQuery.data.email}</p>
                      <div className="flex items-center gap-2 mt-1 flex-wrap">
                        {profileQuery.data.is_verified ? (
                          <Badge variant="secondary" className="text-[10px] gap-0.5"><CheckCircle2 className="h-3 w-3" />인증됨</Badge>
                        ) : (
                          <Badge variant="outline" className="text-[10px] gap-0.5"><XCircle className="h-3 w-3" />미인증</Badge>
                        )}
                        {profileQuery.data.created_at && (
                          <span className="text-[10px] text-muted-foreground">
                            가입: {new Date(profileQuery.data.created_at).toLocaleDateString('ko-KR')}
                          </span>
                        )}
                      </div>
                    </div>
                  </CardContent>
                </Card>
              )}

              <Card>
                <CardHeader className="p-4 sm:p-6">
                  <CardTitle className="text-base sm:text-lg">프로필 정보</CardTitle>
                  <CardDescription>계정 프로필 정보를 업데이트하세요</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 p-4 sm:p-6 pt-0 sm:pt-0">
                  {profileLoading ? (
                    <div className="space-y-4">
                      {[1, 2, 3].map((i) => (
                        <div key={i}>
                          <div className="h-4 w-20 bg-muted animate-pulse rounded mb-2" />
                          <div className="h-10 bg-muted animate-pulse rounded" />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <>
                      <div>
                        <Label className="mb-2 block">사용자 이름</Label>
                        <Input type="text" value={profile.username} disabled />
                        <p className="text-xs text-muted-foreground mt-1">사용자 이름은 변경할 수 없습니다</p>
                      </div>
                      <div>
                        <Label className="mb-2 block">이메일</Label>
                        <Input
                          type="email" placeholder="user@example.com"
                          value={profile.email}
                          onChange={(e) => setProfile({ ...profile, email: e.target.value })}
                          data-testid="profile-email" aria-label="이메일 주소"
                        />
                      </div>
                      <div>
                        <Label className="mb-2 block">표시 이름</Label>
                        <Input
                          type="text" placeholder="관리자"
                          value={profile.full_name}
                          onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
                          data-testid="profile-fullname" aria-label="표시 이름"
                        />
                      </div>
                      <div>
                        <Label className="mb-2 block flex items-center gap-1">
                          <Phone className="h-3.5 w-3.5" /> 전화번호
                        </Label>
                        <Input
                          type="tel" placeholder="010-1234-5678"
                          value={profile.phone}
                          onChange={(e) => setProfile({ ...profile, phone: e.target.value })}
                          data-testid="profile-phone" aria-label="전화번호"
                        />
                        <p className="text-xs text-muted-foreground mt-1">주문 체결 SMS 알림에 사용됩니다</p>
                      </div>
                      {/* #5 Dirty-state aware save */}
                      <Button
                        className="w-full"
                        onClick={handleSaveProfile}
                        disabled={updateProfileMutation.isPending || !profileDataLoaded || profileError || !profileDirty}
                      >
                        {updateProfileMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                        {saveBtnLabel(updateProfileMutation.isPending, profileDirty, '저장 중...', '변경 사항 저장')}
                      </Button>
                    </>
                  )}
                </CardContent>
              </Card>

              {/* Danger Zone */}
              <Card className="border-destructive/50">
                <CardHeader className="p-4 sm:p-6">
                  <CardTitle className="text-destructive text-base sm:text-lg">위험 영역</CardTitle>
                  <CardDescription>계정에 대한 되돌릴 수 없는 작업</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 p-4 sm:p-6 pt-0 sm:pt-0">
                  <Button
                    variant="outline"
                    className="w-full border-amber-500 text-amber-500 hover:bg-amber-500/10"
                    onClick={handleLogout}
                    disabled={loggingOut}
                  >
                    {loggingOut ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <LogOut className="mr-2 h-4 w-4" />}
                    로그아웃
                  </Button>
                  <Button variant="destructive" className="w-full" onClick={handleLogoutAll} disabled={loggingOut}>
                    {loggingOut ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <LogOut className="mr-2 h-4 w-4" />}
                    모든 기기에서 로그아웃
                  </Button>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Security sub-tab */}
          {accountSubTab === 'security' && <SecurityTab />}

          {/* #2 Trading Settings sub-tab */}
          {accountSubTab === 'trading' && (
            <div className="grid gap-4 sm:gap-6 max-w-2xl">
              <Card>
                <CardHeader className="p-4 sm:p-6">
                  <CardTitle className="text-base sm:text-lg">거래 설정</CardTitle>
                  <CardDescription>주문 실행 관련 기본값을 설정하세요</CardDescription>
                </CardHeader>
                <CardContent className="space-y-5 p-4 sm:p-6 pt-0 sm:pt-0">
                  {/* One-Click Trading */}
                  <div className="flex items-center justify-between gap-3">
                    <div className="space-y-0.5">
                      <p className="text-sm font-medium">원클릭 트레이딩</p>
                      <p className="text-xs text-muted-foreground">확인 없이 즉시 주문 실행</p>
                    </div>
                    <Switch
                      checked={tradingSettings.oneClickTrading}
                      onCheckedChange={(v) => tradingSettings.setOneClickTrading(v)}
                      aria-label="원클릭 트레이딩"
                    />
                  </div>

                  {/* Default Order Type */}
                  <div className="space-y-2">
                    <Label>기본 주문 유형</Label>
                    <Select
                      value={tradingSettings.defaultOrderType}
                      onValueChange={(v) => tradingSettings.updateSettings({ defaultOrderType: v as 'MARKET' | 'LIMIT' })}
                    >
                      <SelectTrigger><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="LIMIT">지정가 (LIMIT)</SelectItem>
                        <SelectItem value="MARKET">시장가 (MARKET)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  {/* Default Quantity */}
                  <div className="space-y-2">
                    <Label>기본 주문 수량</Label>
                    <Input
                      type="number" min={1}
                      value={tradingSettings.defaultOrderQuantity}
                      onChange={(e) => tradingSettings.updateSettings({ defaultOrderQuantity: Number.parseInt(e.target.value, 10) || 1 })}
                    />
                  </div>

                  {/* Slippage */}
                  <div className="space-y-2">
                    <Label>슬리피지 허용 (%)</Label>
                    <Input
                      type="number" min={0} max={10} step={0.1}
                      value={tradingSettings.slippageTolerance}
                      onChange={(e) => tradingSettings.updateSettings({ slippageTolerance: Number.parseFloat(e.target.value) || 0 })}
                    />
                  </div>
                </CardContent>
              </Card>

              {/* Risk Management */}
              <Card>
                <CardHeader className="p-4 sm:p-6">
                  <CardTitle className="text-base sm:text-lg flex items-center gap-2">
                    <Shield className="h-4 w-4" /> 리스크 관리
                  </CardTitle>
                  <CardDescription>자동 손절/익절 및 포지션 제한</CardDescription>
                </CardHeader>
                <CardContent className="space-y-5 p-4 sm:p-6 pt-0 sm:pt-0">
                  <div className="flex items-center justify-between gap-3">
                    <div className="space-y-0.5">
                      <p className="text-sm font-medium">자동 손절</p>
                      <p className="text-xs text-muted-foreground">손실이 기준을 초과하면 자동 매도</p>
                    </div>
                    <Switch
                      checked={tradingSettings.enableStopLoss}
                      onCheckedChange={(v) => tradingSettings.updateSettings({ enableStopLoss: v })}
                    />
                  </div>
                  {tradingSettings.enableStopLoss && (
                    <div className="space-y-2 pl-4 border-l-2 border-red-500/30">
                      <Label>손절 비율 (%)</Label>
                      <Input
                        type="number" min={0.1} max={50} step={0.1}
                        value={tradingSettings.defaultStopLossPercent}
                        onChange={(e) => tradingSettings.updateSettings({ defaultStopLossPercent: Number.parseFloat(e.target.value) || 2 })}
                      />
                    </div>
                  )}

                  <div className="flex items-center justify-between gap-3">
                    <div className="space-y-0.5">
                      <p className="text-sm font-medium">자동 익절</p>
                      <p className="text-xs text-muted-foreground">이익이 기준을 초과하면 자동 매도</p>
                    </div>
                    <Switch
                      checked={tradingSettings.enableTakeProfit}
                      onCheckedChange={(v) => tradingSettings.updateSettings({ enableTakeProfit: v })}
                    />
                  </div>
                  {tradingSettings.enableTakeProfit && (
                    <div className="space-y-2 pl-4 border-l-2 border-green-500/30">
                      <Label>익절 비율 (%)</Label>
                      <Input
                        type="number" min={0.1} max={100} step={0.1}
                        value={tradingSettings.defaultTakeProfitPercent}
                        onChange={(e) => tradingSettings.updateSettings({ defaultTakeProfitPercent: Number.parseFloat(e.target.value) || 5 })}
                      />
                    </div>
                  )}

                  <div className="space-y-2">
                    <Label>최대 포지션 비중 (% of 포트폴리오)</Label>
                    <Input
                      type="number" min={1} max={100} step={1}
                      value={tradingSettings.maxPositionSize}
                      onChange={(e) => tradingSettings.updateSettings({ maxPositionSize: Number.parseFloat(e.target.value) || 10 })}
                    />
                    <p className="text-xs text-muted-foreground">단일 종목이 전체 포트폴리오에서 차지할 수 있는 최대 비중</p>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </TabsContent>

        {/* ═══ Notifications Tab (settings + alerts + center) ═══ */}
        <TabsContent value="notifications" className="mt-0 space-y-4">
          <div className="flex gap-1 flex-wrap">
            {[
              { key: 'settings', label: '알림 설정' },
              { key: 'price-alerts', label: '가격 알림' },
              { key: 'notification-center', label: '알림 센터' },
            ].map(({ key, label }) => (
              <Button
                key={key}
                variant={notifSubTab === key ? 'default' : 'ghost'}
                size="sm"
                onClick={() => setNotifSubTab(key)}
              >
                {label}
              </Button>
            ))}
          </div>

          {notifSubTab === 'settings' && (
            <div className="grid gap-4 max-w-2xl">
              <Card>
                <CardHeader className="p-4 sm:p-6">
                  <CardTitle className="text-base sm:text-lg">알림 설정</CardTitle>
                  <CardDescription>수신할 알림을 선택하세요</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 sm:space-y-5 p-4 sm:p-6 pt-0 sm:pt-0">
                  {[
                    { key: 'orderExecuted' as const, label: '주문 체결', desc: '주문이 체결되면 알림을 받습니다' },
                    { key: 'priceAlerts' as const, label: '가격 알림', desc: '목표 가격에 도달하면 알림을 받습니다' },
                    { key: 'newsAlerts' as const, label: '뉴스 알림', desc: '중요한 시장 뉴스 업데이트를 받습니다' },
                    { key: 'systemAlerts' as const, label: '시스템 알림', desc: '중요 시스템 및 보안 알림' },
                  ].map(({ key, label, desc }) => (
                    <div key={key} className="flex items-center justify-between gap-3">
                      <div className="space-y-0.5">
                        <p className="text-sm font-medium">{label}</p>
                        <p className="text-xs text-muted-foreground">{desc}</p>
                      </div>
                      <Switch
                        checked={notifications[key]}
                        onCheckedChange={(checked) => setNotifications({ ...notifications, [key]: checked })}
                        aria-label={label}
                      />
                    </div>
                  ))}
                  {/* #5 Dirty-state aware save */}
                  <Button
                    className="w-full"
                    onClick={handleSaveNotifications}
                    disabled={updatePrefsMutation.isPending || !notifDirty}
                  >
                    {updatePrefsMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                    {saveBtnLabel(updatePrefsMutation.isPending, notifDirty, '저장 중...', '환경설정 저장')}
                  </Button>
                </CardContent>
              </Card>

              {/* #4 Telegram Integration Status */}
              <Card>
                <CardHeader className="p-4 sm:p-6">
                  <CardTitle className="text-base sm:text-lg flex items-center gap-2">
                    <Send className="h-4 w-4" /> 텔레그램 연동
                  </CardTitle>
                  <CardDescription>텔레그램으로 실시간 알림을 받으세요</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 p-4 sm:p-6 pt-0 sm:pt-0">
                  <TelegramStatus
                    data={notifSettingsQuery.data}
                    isLoading={notifSettingsQuery.isLoading}
                    onTest={handleSendTelegramTest}
                    testPending={sendTelegramTest.isPending}
                  />
                </CardContent>
              </Card>
            </div>
          )}

          {notifSubTab === 'price-alerts' && <AlertsPage />}
          {notifSubTab === 'notification-center' && <NotificationsPage />}
        </TabsContent>

        {/* ═══ Appearance Tab ═══ */}
        <TabsContent value="appearance" className="mt-0">
          <ThemeSettingsPanel />
        </TabsContent>

        {/* ═══ Integration Tab (KIS + System) ═══ */}
        <TabsContent value="integration" className="mt-0 space-y-4">
          <div className="flex gap-1 flex-wrap">
            {[
              { key: 'kis', label: 'KIS 연동', icon: Landmark },
              { key: 'ai-model', label: 'AI 모델', icon: Bot },
              { key: 'system-status', label: '시스템 상태', icon: RefreshCw },
              { key: 'system-logs', label: '시스템 로그', icon: Terminal },
              { key: 'kibana', label: 'Kibana', icon: BarChart3 },
            ].map(({ key, label, icon: Icon }) => (
              <Button
                key={key}
                variant={integrationSubTab === key ? 'default' : 'ghost'}
                size="sm"
                onClick={() => setIntegrationSubTab(key)}
              >
                <Icon className="mr-1 h-3.5 w-3.5" />{label}
              </Button>
            ))}
          </div>

          {integrationSubTab === 'kis' && <KISIntegrationTab />}
          {integrationSubTab === 'ai-model' && <AIModelTab />}
          {integrationSubTab === 'system-status' && <StatusPage />}
          {integrationSubTab === 'system-logs' && <LogViewerWidget />}
          {integrationSubTab === 'kibana' && <KibanaPanel />}
        </TabsContent>

        {/* ═══ Admin Tab ═══ */}
        <TabsContent value="admin" className="mt-0">
          <RequireScope scope="admin">
            <AdminPage />
          </RequireScope>
        </TabsContent>
      </Tabs>
    </div>
  )
}
