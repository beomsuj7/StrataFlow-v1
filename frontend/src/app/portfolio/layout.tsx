import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: '포트폴리오 | TradePro',
  description: '보유 종목, 자산 배분, 수익률 분석 등 포트폴리오를 종합적으로 관리하세요.',
}

export default function PortfolioLayout({ children }: { children: React.ReactNode }) {
  return children
}
