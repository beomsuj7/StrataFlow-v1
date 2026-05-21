import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'
import { Providers } from './providers'
import { AppLayout } from '@/components/layout/app-layout'
import { enableMapSet } from 'immer'

// Enable Immer Map/Set support for Zustand stores that use Map/Set in state
enableMapSet()

const inter = Inter({ 
  subsets: ['latin'],
  display: 'swap', // Font optimization: prevents FOIT (Flash of Invisible Text)
})

export const metadata: Metadata = {
  title: 'TradePro 트레이딩 플랫폼',
  description: '실시간 시장 데이터와 AI 분석을 활용한 한국 주식 트레이딩 플랫폼',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <body className={inter.className}>
          <Providers>
            <AppLayout>
              {children}
            </AppLayout>
          </Providers>
      </body>
    </html>
  )
}
