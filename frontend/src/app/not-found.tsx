import { Home } from 'lucide-react'
import Link from 'next/link'

export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center space-y-6 text-center px-4">
      <div className="space-y-1">
        <p className="text-8xl font-bold text-primary/20">404</p>
        <h2 className="text-2xl font-bold tracking-tight">페이지를 찾을 수 없습니다</h2>
        <p className="text-muted-foreground max-w-md">
          찾으시는 페이지가 존재하지 않거나 이동되었습니다.
        </p>
      </div>

      <Link
        href="/dashboard"
        className="inline-flex items-center justify-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground ring-offset-background transition-colors hover:bg-primary/90"
      >
        <Home className="h-4 w-4" />
        대시보드로 돌아가기
      </Link>
    </div>
  )
}
