'use client'

import { useFlushCache, useMaintenanceMode, useTriggerESSync } from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { AlertTriangle, Trash2, Loader2, Database } from 'lucide-react'
import { toast } from 'react-hot-toast'

export default function AdminMaintenanceTab() {
  const flushCacheMutation = useFlushCache({
    onSuccess: () => {
      toast.success('캐시가 삭제되었습니다', { icon: '🗑️' })
    },
    onError: () => toast.error('캐시 삭제 실패', { icon: '[FAIL]' }),
  })

  const emergencyStopMutation = useMaintenanceMode({
    onSuccess: () => toast.success('긴급 정지 실행됨 -- 유지보수 모드 활성화', { icon: '🛑' }),
    onError: () => toast.error('긴급 정지 실패'),
  })

  const esSyncMutation = useTriggerESSync({
    onSuccess: (data) => {
      if (data.success) {
        toast.success(`ES 동기화 완료: ${data.message}`)
      } else {
        toast.error(`ES 동기화 실패: ${data.message}`)
      }
    },
    onError: () => toast.error('Elasticsearch 동기화 요청 실패'),
  })

  return (
    <div className="grid gap-6 max-w-2xl">
      <Card className="border-amber-500/50">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-500" />
            캐시 관리
          </CardTitle>
          <CardDescription>Redis 캐시 및 세션 데이터 관리</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            캐시 삭제 시 사용자 세션, 시장 데이터 캐시, 임시 계산 등 모든 캐시 데이터가
            삭제됩니다. 이 작업은 되돌릴 수 없습니다.
          </p>
          <Button
            variant="outline"
            className="w-full border-amber-500 text-amber-500 hover:bg-amber-500/10"
            onClick={() => {
              if (confirm('[WARN] 모든 캐시 데이터가 삭제됩니다. 계속하시겠습니까?')) {
                flushCacheMutation.mutate()
              }
            }}
            disabled={flushCacheMutation.isPending}
          >
            {flushCacheMutation.isPending ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                캐시 삭제 중...
              </>
            ) : (
              <>
                <Trash2 className="mr-2 h-4 w-4" />
                전체 캐시 삭제
              </>
            )}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Database className="h-5 w-5 text-blue-500" />
            Elasticsearch 동기화
          </CardTitle>
          <CardDescription>뉴스 및 감성 분석 데이터를 Elasticsearch에 동기화</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            최신 뉴스 기사와 감성 분석 결과를 Elasticsearch 인덱스에 증분 동기화합니다.
            크롤러 스케줄러가 5분마다 자동 실행하지만, 수동으로 트리거할 수도 있습니다.
          </p>
          <Button
            variant="outline"
            className="w-full"
            onClick={() => esSyncMutation.mutate()}
            disabled={esSyncMutation.isPending}
          >
            {esSyncMutation.isPending ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                동기화 중...
              </>
            ) : (
              <>
                <Database className="mr-2 h-4 w-4" />
                ES 수동 동기화 실행
              </>
            )}
          </Button>
        </CardContent>
      </Card>

      <Card className="border-destructive/50">
        <CardHeader>
          <CardTitle className="text-destructive">위험 영역</CardTitle>
          <CardDescription>중요 시스템 작업</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-xs text-muted-foreground">
            이 작업들은 되돌릴 수 없으며 서비스 중단을 초래할 수 있습니다.
            주의하여 사용하세요.
          </p>
          <Button
            variant="destructive"
            className="w-full"
            disabled={emergencyStopMutation.isPending}
            onClick={() => {
              if (confirm('[WARN] 모든 실행 중인 트레이딩 봇이 즉시 중지됩니다. 계속하시겠습니까?')) {
                emergencyStopMutation.mutate()
              }
            }}
          >
            {emergencyStopMutation.isPending ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <AlertTriangle className="mr-2 h-4 w-4" />
            )}
            긴급 전체 봇 정지
          </Button>
        </CardContent>
      </Card>
    </div>
  )
}
