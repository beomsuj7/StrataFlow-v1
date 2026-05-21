// Navigation Menu Items -- 5-Category Information Architecture
// requiredScopes: 해당 메뉴 접근에 필요한 최소 scope.
// "admin" scope는 모든 메뉴에 자동 접근 가능 (auth-store에서 처리).

export type NavGroup = 'dashboard' | 'trading' | 'research' | 'algo' | 'system'

export interface NavItem {
  title: string
  href: string
  icon: string
  description: string
  group: NavGroup
  requiredScopes: readonly string[]
}

export interface NavCategory {
  key: NavGroup
  labelKey: string
  emoji: string
  items: NavItem[]
}

const ALL_NAV_ITEMS: NavItem[] = [
  // -- 대시보드 --
  {
    title: '대시보드',
    href: '/dashboard',
    icon: 'LayoutDashboard',
    description: '포트폴리오 요약, 봇 상태, 시장 센티먼트',
    group: 'dashboard',
    requiredScopes: ['read'],
  },
  // -- 매매 및 자산 (Trading & Assets) --
  {
    title: '터미널',
    href: '/terminal',
    icon: 'TrendingUp',
    description: '국내·해외주식, 선물옵션, 채권 통합 트레이딩',
    group: 'trading',
    requiredScopes: ['trade'],
  },
  {
    title: '포지션',
    href: '/portfolio',
    icon: 'PieChart',
    description: '종합잔고, 손익/성과, 포지션 관리',
    group: 'trading',
    requiredScopes: ['read'],
  },
  // -- 리서치 및 AI (Research & AI) --
  {
    title: 'AI 인텔리전스',
    href: '/intelligence',
    icon: 'Sparkles',
    description: '기업재무, 이벤트/공시, 수급/투자의견, AI분석',
    group: 'research',
    requiredScopes: ['read'],
  },
  {
    title: '스캐너',
    href: '/market',
    icon: 'Target',
    description: '시장/업종, 순위/랭킹, 종목 스크리닝',
    group: 'research',
    requiredScopes: ['read'],
  },
  // -- 전략 및 봇 (Algo & Bot) --
  {
    title: '전략',
    href: '/strategy',
    icon: 'FlaskConical',
    description: '전략 관리, 파라미터 최적화',
    group: 'algo',
    requiredScopes: ['trade'],
  },
  // -- 설정 및 관리 (System) --
  {
    title: '설정',
    href: '/settings',
    icon: 'Settings',
    description: '계좌, 알림 관리',
    group: 'system',
    requiredScopes: ['read'],
  },
]

// Flat list for backward-compat
export const NAV_ITEMS = ALL_NAV_ITEMS

// Grouped navigation categories for sidebar
export const NAV_CATEGORIES: NavCategory[] = [
  {
    key: 'dashboard',
    labelKey: 'navGroups.dashboard',
    emoji: '📊',
    items: ALL_NAV_ITEMS.filter((i) => i.group === 'dashboard'),
  },
  {
    key: 'trading',
    labelKey: 'navGroups.trading',
    emoji: '⚡',
    items: ALL_NAV_ITEMS.filter((i) => i.group === 'trading'),
  },
  {
    key: 'research',
    labelKey: 'navGroups.research',
    emoji: '🧠',
    items: ALL_NAV_ITEMS.filter((i) => i.group === 'research'),
  },
  {
    key: 'algo',
    labelKey: 'navGroups.algo',
    emoji: '🤖',
    items: ALL_NAV_ITEMS.filter((i) => i.group === 'algo'),
  },
  {
    key: 'system',
    labelKey: 'navGroups.system',
    emoji: '⚙️',
    items: ALL_NAV_ITEMS.filter((i) => i.group === 'system'),
  },
]
