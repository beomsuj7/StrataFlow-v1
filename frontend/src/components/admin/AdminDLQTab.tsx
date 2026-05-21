'use client'

import { useState } from 'react'
import { useDLQTasks, useReplayDLQ } from '@/lib/hooks/use-queries'
import type { DLQTaskItem } from '@/types/api-types'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import {
  Inbox, Clock, RefreshCw, Loader2, CheckCircle2, XCircle,
  Play, CheckSquare, Square, AlertCircle,
} from 'lucide-react'
import { toast } from 'react-hot-toast'
import { cn } from '@/lib/utils'

export default function AdminDLQTab() {
  const [selectedTasks, setSelectedTasks] = useState<Set<string>>(new Set())

  const { data: dlqData, isPending: dlqLoading, isError: dlqError, refetch: refetchDLQ } = useDLQTasks({ enabled: true })
  const replayMutation = useReplayDLQ()

  const toggleTask = (taskId: string) => {
    setSelectedTasks(prev => {
      const next = new Set(prev)
      if (next.has(taskId)) next.delete(taskId)
      else next.add(taskId)
      return next
    })
  }

  const toggleAllTasks = (tasks: DLQTaskItem[]) => {
    if (selectedTasks.size === tasks.length) {
      setSelectedTasks(new Set())
    } else {
      setSelectedTasks(new Set(tasks.map(t => t.task_id)))
    }
  }

  const handleReplay = () => {
    if (selectedTasks.size === 0) return
    replayMutation.mutate(Array.from(selectedTasks), {
      onSuccess: (data) => {
        toast.success(data.message)
        setSelectedTasks(new Set())
      },
      onError: () => toast.error('DLQ 재실행 실패'),
    })
  }

  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">전체</CardTitle>
            <Inbox className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{dlqData?.stats?.total ?? 0}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">대기 중</CardTitle>
            <Clock className="h-4 w-4 text-amber-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-amber-500">{dlqData?.stats?.pending_count ?? 0}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">폐기됨</CardTitle>
            <XCircle className="h-4 w-4 text-red-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-red-500">{dlqData?.stats?.abandoned_count ?? 0}</div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">재시도 예약</CardTitle>
            <RefreshCw className="h-4 w-4 text-blue-500" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-blue-500">{dlqData?.stats?.scheduled_count ?? 0}</div>
          </CardContent>
        </Card>
      </div>

      {/* Task Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Inbox className="h-5 w-5" />
                Dead Letter Queue 관리
              </CardTitle>
              <CardDescription>실패한 비동기 작업 조회 및 재실행</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => refetchDLQ()}
                disabled={dlqLoading}
              >
                {dlqLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
              </Button>
              <Button
                size="sm"
                disabled={selectedTasks.size === 0 || replayMutation.isPending}
                onClick={handleReplay}
              >
                {replayMutation.isPending ? (
                  <Loader2 className="h-4 w-4 mr-2 animate-spin" />
                ) : (
                  <Play className="h-4 w-4 mr-2" />
                )}
                재실행 ({selectedTasks.size})
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {dlqLoading ? (
            <div className="space-y-3">
              {[1, 2, 3].map(i => (
                <div key={i} className="h-12 bg-muted animate-pulse rounded" />
              ))}
            </div>
          ) : dlqError ? (
            <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
              <AlertCircle className="h-10 w-10 mb-3 text-destructive" />
              <p className="text-sm font-medium text-destructive">DLQ 데이터를 불러오지 못했습니다</p>
              <Button variant="outline" size="sm" className="mt-3" onClick={() => refetchDLQ()}>
                <RefreshCw className="mr-1 h-3 w-3" />
                다시 시도
              </Button>
            </div>
          ) : (() => {
            const allTasks = [...(dlqData?.pending ?? []), ...(dlqData?.abandoned ?? [])];
            if (allTasks.length === 0) {
              return (
                <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
                  <CheckCircle2 className="h-12 w-12 mb-3 text-green-500" />
                  <p className="text-lg font-medium">DLQ 비어있음</p>
                  <p className="text-sm">실패한 작업이 없습니다</p>
                </div>
              );
            }
            return (
              <div className="space-y-1">
                {/* Table header */}
                <div className="grid grid-cols-12 gap-2 px-3 py-2 text-xs font-medium text-muted-foreground border-b">
                  <span className="col-span-1 flex items-center">
                    <button
                      className="p-0 bg-transparent border-none cursor-pointer"
                      onClick={() => toggleAllTasks(allTasks)}
                    >
                      {selectedTasks.size === allTasks.length ? (
                        <CheckSquare className="h-4 w-4" />
                      ) : (
                        <Square className="h-4 w-4" />
                      )}
                    </button>
                  </span>
                  <span className="col-span-2">ID</span>
                  <span className="col-span-2">유형</span>
                  <span className="col-span-3">오류 메시지</span>
                  <span className="col-span-1">카테고리</span>
                  <span className="col-span-1">재시도</span>
                  <span className="col-span-1">상태</span>
                  <span className="col-span-1">시간</span>
                </div>
                {allTasks.map(task => (
                  <div
                    key={task.task_id}
                    className={cn(
                      'grid grid-cols-12 gap-2 items-center px-3 py-2.5 rounded-lg transition-colors',
                      selectedTasks.has(task.task_id)
                        ? 'bg-primary/5 border border-primary/20'
                        : 'hover:bg-muted/50'
                    )}
                  >
                    <span className="col-span-1 flex items-center">
                      <button
                        className="p-0 bg-transparent border-none cursor-pointer"
                        onClick={() => toggleTask(task.task_id)}
                      >
                        {selectedTasks.has(task.task_id) ? (
                          <CheckSquare className="h-4 w-4 text-primary" />
                        ) : (
                          <Square className="h-4 w-4" />
                        )}
                      </button>
                    </span>
                    <span className="col-span-2 font-mono text-xs truncate" title={task.task_id}>
                      {task.task_id.slice(0, 12)}…
                    </span>
                    <span className="col-span-2 text-sm truncate">{task.task_type}</span>
                    <span className="col-span-3 text-xs text-muted-foreground truncate" title={task.error_message}>
                      {task.error_message || '--'}
                    </span>
                    <span className="col-span-1">
                      <Badge
                        variant="outline"
                        className={cn('text-[10px]',
                          task.error_category === 'transient' && 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20',
                          task.error_category === 'retriable' && 'bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/20',
                          task.error_category === 'permanent' && 'bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/20',
                          task.error_category === 'unknown' && 'bg-gray-500/10 text-gray-600 dark:text-gray-400 border-gray-500/20',
                        )}
                      >
                        {task.error_category}
                      </Badge>
                    </span>
                    <span className="col-span-1 text-xs text-center">
                      {task.retry_count}/{task.max_retries}
                    </span>
                    <span className="col-span-1">
                      <Badge
                        variant="outline"
                        className={cn('text-[10px]',
                          task.status === 'pending' && 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20',
                          task.status === 'abandoned' && 'bg-red-500/10 text-red-600 dark:text-red-400 border-red-500/20',
                        )}
                      >
                        {task.status === 'pending' ? '대기' : '폐기'}
                      </Badge>
                    </span>
                    <span className="col-span-1 text-[10px] text-muted-foreground truncate" title={task.failed_at}>
                      {task.failed_at ? new Date(task.failed_at).toLocaleString('ko-KR', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '--'}
                    </span>
                  </div>
                ))}
              </div>
            );
          })()}
        </CardContent>
      </Card>
    </div>
  )
}
