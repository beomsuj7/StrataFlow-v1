'use client'

import { useState, useEffect, useCallback } from 'react'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Loader2, Bot, CheckCircle2, Sparkles } from 'lucide-react'
import { toast } from 'react-hot-toast'
import { API_BASE_URL } from '@/lib/api/config'

interface ModelInfo {
  id: string
  name: string
  free: boolean
}

interface ModelsResponse {
  current: string
  provider: string
  models: ModelInfo[]
}

function getAuthHeaders(): Record<string, string> {
  const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  }
}

export default function AIModelTab() {
  const [data, setData] = useState<ModelsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [changing, setChanging] = useState<string | null>(null)

  const fetchModels = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/ai/models`, { headers: getAuthHeaders() })
      if (!res.ok) throw new Error('Failed to fetch models')
      const json = await res.json()
      setData(json)
    } catch {
      toast.error('모델 목록 조회 실패')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchModels() }, [fetchModels])

  const handleSelect = async (modelId: string) => {
    setChanging(modelId)
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/ai/models/current`, {
        method: 'PUT',
        headers: getAuthHeaders(),
        body: JSON.stringify({ model: modelId }),
      })
      if (!res.ok) throw new Error('Failed to change model')
      const json = await res.json()
      setData(prev => prev ? { ...prev, current: json.model } : prev)
      toast.success(`모델 변경: ${modelId}`)
    } catch {
      toast.error('모델 변경 실패')
    } finally {
      setChanging(null)
    }
  }

  if (loading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        </CardContent>
      </Card>
    )
  }

  // Split models into categories
  const gemmaModels = data?.models.filter(m => m.id.startsWith('gemma')) ?? []
  const geminiModels = data?.models.filter(m => m.id.startsWith('gemini') && !m.id.includes('tts') && !m.id.includes('robotics') && !m.id.includes('computer-use') && !m.id.includes('deep-research') && !m.id.includes('image') && !m.id.includes('banana')) ?? []

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bot className="h-5 w-5" />
            AI 모델 설정
          </CardTitle>
          <CardDescription>
            AI 분석, 브리핑, 추천에 사용할 LLM 모델을 선택합니다.
            현재 프로바이더: <Badge variant="secondary">{data?.provider?.toUpperCase()}</Badge>
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="mb-3 flex items-center gap-2 text-sm">
            <CheckCircle2 className="h-4 w-4 text-green-500" />
            현재 모델: <span className="font-semibold">{data?.current}</span>
          </div>
        </CardContent>
      </Card>

      {/* Gemma Models */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Gemma 모델 (오픈소스)</CardTitle>
          <CardDescription>Google 오픈소스 LLM — 무료 사용 가능</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2">
            {gemmaModels.map(m => (
              <ModelRow key={m.id} model={m} current={data?.current ?? ''} changing={changing} onSelect={handleSelect} />
            ))}
            {gemmaModels.length === 0 && <p className="text-sm text-muted-foreground">Gemma 모델 없음</p>}
          </div>
        </CardContent>
      </Card>

      {/* Gemini Models */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Gemini 모델</CardTitle>
          <CardDescription>Google Gemini API — Flash 모델은 무료 tier 포함</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid gap-2">
            {geminiModels.map(m => (
              <ModelRow key={m.id} model={m} current={data?.current ?? ''} changing={changing} onSelect={handleSelect} />
            ))}
            {geminiModels.length === 0 && <p className="text-sm text-muted-foreground">Gemini 모델 없음</p>}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

function ModelRow({ model, current, changing, onSelect }: {
  model: ModelInfo
  current: string
  changing: string | null
  onSelect: (id: string) => void
}) {
  const isCurrent = model.id === current
  const isChanging = changing === model.id

  return (
    <div className={`flex items-center justify-between rounded-lg border p-3 transition-colors ${isCurrent ? 'border-primary bg-primary/5' : 'hover:bg-muted/50'}`}>
      <div className="flex items-center gap-3 min-w-0">
        <div>
          <div className="font-medium text-sm flex items-center gap-1.5">
            {model.name}
            {model.free && <Badge variant="secondary" className="text-[10px] px-1 py-0 bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300">무료</Badge>}
            {isCurrent && <Badge variant="default" className="text-[10px] px-1 py-0">사용 중</Badge>}
          </div>
          <p className="text-xs text-muted-foreground font-mono">{model.id}</p>
        </div>
      </div>
      <Button
        size="sm"
        variant={isCurrent ? 'outline' : 'default'}
        disabled={isCurrent || isChanging}
        onClick={() => onSelect(model.id)}
      >
        {isChanging ? <Loader2 className="h-3 w-3 animate-spin" /> : isCurrent ? '사용 중' : '선택'}
      </Button>
    </div>
  )
}
