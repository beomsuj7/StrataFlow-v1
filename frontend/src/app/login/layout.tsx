import type { Metadata } from 'next'

export const metadata: Metadata = {
  title: '로그인 - TradePro',
  description: 'TradePro 플랫폼에 로그인',
}

export default function LoginLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-background via-background to-primary/5 px-4">
      <div className="w-full max-w-md">
        {children}
      </div>
    </div>
  )
}
