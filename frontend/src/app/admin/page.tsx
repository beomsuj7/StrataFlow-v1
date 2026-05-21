'use client'

import AdminPage from '@/components/views/AdminPage'
import { RequireScope } from '@/components/auth/RequireScope'

export default function AdminRoute() {
  return (
    <RequireScope scope="admin">
      <AdminPage />
    </RequireScope>
  )
}
