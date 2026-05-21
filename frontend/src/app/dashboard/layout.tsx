import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: '대시보드 | TradePro',
  description: '포트폴리오 요약, 실시간 시장 동향, 최근 거래 내역을 한눈에 확인하세요.',
}

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children
}
