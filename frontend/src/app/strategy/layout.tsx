import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: '전략 | TradePro',
  description: '자동 매매 전략을 생성, 관리하고 백테스트로 성과를 검증하세요.',
}

export default function StrategyLayout({ children }: { children: React.ReactNode }) {
  return children
}
