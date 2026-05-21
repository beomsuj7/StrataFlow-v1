'use client'

import dynamic from 'next/dynamic'
import { Suspense } from 'react'
import { DashboardSkeleton } from '@/components/ui/skeletons'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'

const StatusPage = dynamic(() => import('@/components/views/StatusPage'), {
  loading: () => <DashboardSkeleton />,
})

export default function StatusRoute() {
  return (
    <ErrorBoundary name="StatusPage">
      <Suspense fallback={<DashboardSkeleton />}>
        <StatusPage />
      </Suspense>
    </ErrorBoundary>
  )
}
