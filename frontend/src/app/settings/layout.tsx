import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: '설정 | TradePro',
  description: '프로필, API 키, 알림, 테마 등 플랫폼 설정을 관리하세요.',
}

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  return children
}
