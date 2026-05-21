'use client'

import { useState } from 'react'
import { useAdminUsers, useUpdateUserRole } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Badge } from '@/components/ui/badge'
import { Users, Search, RefreshCw, UserX, UserCheck, AlertCircle } from 'lucide-react'
import { toast } from 'react-hot-toast'

export default function AdminUsersTab() {
  const [userSearch, setUserSearch] = useState('')

  const { data: usersData, isLoading: usersLoading, isError: usersError, refetch: refetchUsers } = useAdminUsers(userSearch || undefined)

  const updateUserMutation = useUpdateUserRole({
    onSuccess: () => {
      toast.success('사용자가 업데이트되었습니다')
    },
    onError: () => toast.error('사용자 업데이트 실패'),
  })

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Users className="h-5 w-5" />
              사용자 관리
            </CardTitle>
            <CardDescription>플랫폼 사용자 조회, 검색 및 관리</CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                className="pl-9 w-64"
                placeholder="사용자명 또는 이메일 검색..."
                value={userSearch}
                onChange={(e) => setUserSearch(e.target.value)}
              />
            </div>
            <Button variant="outline" size="icon" onClick={() => refetchUsers()}>
              <RefreshCw className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent>
        {usersLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map(i => (
              <div key={i} className="flex items-center gap-4 p-3 animate-pulse">
                <div className="h-8 w-8 rounded-full bg-muted" />
                <div className="flex-1 space-y-1">
                  <div className="h-4 w-32 bg-muted rounded" />
                  <div className="h-3 w-48 bg-muted rounded" />
                </div>
              </div>
            ))}
          </div>
        ) : usersError ? (
          <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
            <AlertCircle className="h-10 w-10 mb-3 text-destructive" />
            <p className="text-sm font-medium text-destructive">사용자 목록을 불러오지 못했습니다</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => refetchUsers()}>
              <RefreshCw className="mr-1 h-3 w-3" />
              다시 시도
            </Button>
          </div>
        ) : (
          <div className="space-y-1">
            {/* Table header */}
            <div className="grid grid-cols-12 gap-2 px-3 py-2 text-xs font-medium text-muted-foreground border-b">
              <span className="col-span-3">사용자</span>
              <span className="col-span-3">이메일</span>
              <span className="col-span-2">상태</span>
              <span className="col-span-2">역할</span>
              <span className="col-span-2 text-right">작업</span>
            </div>
            {(usersData?.users ?? []).length === 0 ? (
              <div className="text-center p-8 text-muted-foreground text-sm">사용자를 찾을 수 없습니다</div>
            ) : (
              (usersData?.users ?? []).map(user => (
                <div key={user.id} className="grid grid-cols-12 gap-2 items-center px-3 py-2.5 rounded-lg hover:bg-muted/50 transition-colors">
                  <div className="col-span-3">
                    <div className="font-medium text-sm">{user.username}</div>
                    {user.full_name && <div className="text-xs text-muted-foreground">{user.full_name}</div>}
                  </div>
                  <div className="col-span-3 text-sm text-muted-foreground truncate">{user.email}</div>
                  <div className="col-span-2">
                    {user.is_active ? (
                      <Badge variant="outline" className="text-xs bg-green-500/10 text-green-600 dark:text-green-400 border-green-500/20">
                        <UserCheck className="h-3 w-3 mr-1" /> 활성
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="text-xs bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/20">
                        <UserX className="h-3 w-3 mr-1" /> 비활성
                      </Badge>
                    )}
                  </div>
                  <div className="col-span-2">
                    {user.is_superuser ? (
                      <Badge className="text-xs bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-500/20" variant="outline">관리자</Badge>
                    ) : (
                      <Badge variant="secondary" className="text-xs">사용자</Badge>
                    )}
                  </div>
                  <div className="col-span-2 flex justify-end gap-1">
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-xs h-7"
                      disabled={updateUserMutation.isPending}
                      onClick={() => updateUserMutation.mutate({
                        userId: user.id,
                        data: { is_active: !user.is_active }
                      })}
                    >
                      {user.is_active ? '비활성화' : '활성화'}
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-xs h-7"
                      disabled={updateUserMutation.isPending}
                      onClick={() => updateUserMutation.mutate({
                        userId: user.id,
                        data: { is_superuser: !user.is_superuser }
                      })}
                    >
                      {user.is_superuser ? '강등' : '승격'}
                    </Button>
                  </div>
                </div>
              ))
            )}
            {usersData && usersData.total > 0 && (
              <div className="flex items-center justify-between pt-3 border-t mt-2">
                <span className="text-xs text-muted-foreground">
                  {usersData.total}명 중 {usersData.users.length}명 표시
                </span>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  )
}
