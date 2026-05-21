'use client'

import { useState, useEffect, useRef, useMemo } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { X, Save, RotateCcw, ChevronDown, ChevronRight, Loader2 } from 'lucide-react'
import type { StrategyConfig, StrategyParameterSchema, StrategySchemaResponse } from '@/types/api-types'
import { useStrategySchemas } from '@/lib/hooks/use-strategy-queries'

export interface StrategyConfigModalProps {
  strategy: StrategyConfig | null
  isOpen: boolean
  onClose: () => void
  onSave: (config: Record<string, any>) => void
}

// Fallback schemas when backend is unreachable
const FALLBACK_SCHEMAS: Record<string, StrategyParameterSchema[]> = {
  'default': [
    { name: 'positionSize', label: '포지션 크기 (원)', type: 'number', default: 1000000, group: '자본 관리', min: 100000, max: 100000000, step: 100000, description: '최대 포지션 크기' },
    { name: 'maxPositions', label: '최대 포지션 수', type: 'number', default: 5, group: '자본 관리', min: 1, max: 20, step: 1, description: '최대 동시 포지션 수' },
  ],
}

function groupParameters(params: StrategyParameterSchema[]): Record<string, StrategyParameterSchema[]> {
  const groups: Record<string, StrategyParameterSchema[]> = {}
  for (const p of params) {
    const g = p.group || '기타'
    if (!groups[g]) groups[g] = []
    groups[g].push(p)
  }
  return groups
}

export function StrategyConfigModal({ strategy, isOpen, onClose, onSave }: Readonly<StrategyConfigModalProps>) {
  const [config, setConfig] = useState<Record<string, any>>({})
  const [isDirty, setIsDirty] = useState(false)
  const { data: schemas, isLoading: schemasLoading } = useStrategySchemas()

  // Resolve schema: backend schemas -> fallback
  const schemaMatch = useMemo(() => {
    if (!strategy) return null
    if (schemas) {
      return schemas.find((s) => s.type === strategy.type) || null
    }
    return null
  }, [strategy, schemas])

  const schema = useMemo(() => {
    if (schemaMatch) return schemaMatch.parameters
    if (!strategy) return []
    return FALLBACK_SCHEMAS[strategy.type] || FALLBACK_SCHEMAS.default
  }, [strategy, schemaMatch])

  // Initialize config with strategy values + defaults
  useEffect(() => {
    if (strategy) {
      const initialConfig: Record<string, any> = {}
      // Apply defaults from schema
      schema.forEach((param) => {
        initialConfig[param.name] = param.default
      })
      // Overlay saved strategy parameters
      if (strategy.parameters) {
        Object.entries(strategy.parameters).forEach(([key, value]) => {
          initialConfig[key] = value
        })
      }
      setConfig(initialConfig)
      setIsDirty(false)
    }
  }, [strategy, schema])

  if (!isOpen || !strategy) return null

  const handleChange = (name: string, value: string | number | boolean) => {
    setConfig((prev) => ({ ...prev, [name]: value }))
    setIsDirty(true)
  }

  const handleReset = () => {
    const defaultConfig: Record<string, any> = {}
    schema.forEach((param) => {
      defaultConfig[param.name] = param.default
    })
    setConfig(defaultConfig)
    setIsDirty(true)
  }

  const handleSave = () => {
    onSave(config)
    setIsDirty(false)
    onClose()
  }

  if (!isOpen || !strategy) return null

  return (
    <ModalOverlay onClose={onClose}>
      <ModalContent
        strategy={strategy}
        schema={schema}
        schemaInfo={schemaMatch}
        config={config}
        isDirty={isDirty}
        schemasLoading={schemasLoading}
        onClose={onClose}
        onSave={handleSave}
        onReset={handleReset}
        onChange={handleChange}
      />
    </ModalOverlay>
  )
}

/** Overlay -- closes on backdrop click */
function ModalOverlay({ onClose, children }: Readonly<{ onClose: () => void; children: React.ReactNode }>) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm animate-in fade-in duration-200"
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
      onKeyDown={(e) => { if (e.key === 'Escape') onClose() }}
      role="none"
    >
      {children}
    </div>
  )
}

/** Inner content -- focus trap + keyboard handling */
function ModalContent({
  strategy,
  schema,
  schemaInfo,
  config,
  isDirty,
  schemasLoading,
  onClose,
  onSave,
  onReset,
  onChange,
}: Readonly<{
  strategy: StrategyConfig
  schema: StrategyParameterSchema[]
  schemaInfo: StrategySchemaResponse | null
  config: Record<string, any>
  isDirty: boolean
  schemasLoading: boolean
  onClose: () => void
  onSave: () => void
  onReset: () => void
  onChange: (name: string, value: string | number | boolean) => void
}>) {
  const modalRef = useRef<HTMLDialogElement>(null)
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({})
  const grouped = useMemo(() => groupParameters(schema), [schema])

  // Escape key handler
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.stopPropagation(); onClose() }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  // Focus trap
  useEffect(() => {
    const el = modalRef.current
    if (!el) return
    const focusable = el.querySelectorAll<HTMLElement>(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
    )
    if (focusable.length > 0) focusable[0].focus()
    const trap = (e: KeyboardEvent) => {
      if (e.key !== 'Tab' || focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (e.shiftKey) {
        if (document.activeElement === first) { e.preventDefault(); last.focus() }
      } else if (document.activeElement === last) {
        e.preventDefault(); first.focus()
      }
    }
    document.addEventListener('keydown', trap)
    return () => document.removeEventListener('keydown', trap)
  }, [])

  return (
    <dialog
      ref={modalRef}
      open
      role="dialog"
      aria-modal="true"
      aria-label={`${strategy.name} 전략 설정`}
      data-testid="strategy-config-modal"
      className="bg-card rounded-lg shadow-xl w-full max-w-2xl max-h-[90vh] overflow-hidden animate-in zoom-in-95 duration-200"
    >
        {/* Header */}
        <div className="flex items-center justify-between p-6 border-b">
          <div>
            <h2 className="text-2xl font-bold">{strategy.name}</h2>
            {schemaInfo ? (
              <div className="mt-1">
                <span className="text-xs font-medium bg-primary/10 text-primary px-2 py-0.5 rounded-full">{schemaInfo.label}</span>
                <p className="text-xs text-muted-foreground mt-1">{schemaInfo.description}</p>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground mt-1">전략 파라미터 구성</p>
            )}
          </div>
          <Button variant="ghost" size="sm" onClick={onClose}>
            <X className="h-5 w-5" />
          </Button>
        </div>

        {/* Content */}
        <div className="p-6 overflow-y-auto max-h-[60vh] space-y-4">
          {schemasLoading ? (
            <div className="flex items-center justify-center py-12">
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
              <span className="ml-2 text-muted-foreground">스키마 로딩 중...</span>
            </div>
          ) : (
            <>
            {schema.length > 0 && (
              <div className="text-xs text-muted-foreground flex justify-between items-center pb-1 border-b">
                <span>총 {schema.length}개 파라미터 · {Object.keys(grouped).length}개 그룹</span>
                <button
                  type="button"
                  className="text-xs hover:text-foreground transition-colors"
                  onClick={() => {
                    const allCollapsed = Object.keys(grouped).every(k => collapsedGroups[k])
                    const newState: Record<string, boolean> = {}
                    for (const k of Object.keys(grouped)) newState[k] = !allCollapsed
                    setCollapsedGroups(newState)
                  }}
                >
                  {Object.keys(grouped).every(k => collapsedGroups[k]) ? '전체 펼치기' : '전체 접기'}
                </button>
              </div>
            )}
            {Object.entries(grouped).map(([groupName, params]) => {
              const isCollapsed = collapsedGroups[groupName] ?? false
              return (
                <div key={groupName} className="border rounded-lg overflow-hidden">
                  <button
                    type="button"
                    className="w-full flex items-center justify-between px-4 py-2.5 bg-muted/50 hover:bg-muted transition-colors text-left"
                    onClick={() => setCollapsedGroups((prev) => ({ ...prev, [groupName]: !isCollapsed }))}
                  >
                    <span className="font-semibold text-sm">{groupName}</span>
                    <span className="flex items-center gap-1 text-xs text-muted-foreground">
                      {params.length}개
                      {isCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                    </span>
                  </button>
                  {!isCollapsed && (
                    <div className="p-4 space-y-4">
                      {params.map((param) => (
                        <ParameterField
                          key={param.name}
                          param={param}
                          value={config[param.name]}
                          onChange={onChange}
                        />
                      ))}
                    </div>
                  )}
                </div>
              )
            })}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between p-6 border-t bg-muted/50">
          <Button variant="outline" onClick={onReset} disabled={!isDirty}>
            <RotateCcw className="h-4 w-4 mr-2" />
            기본값으로 초기화
          </Button>
          <div className="flex items-center space-x-2">
            <Button variant="ghost" onClick={onClose}>
              취소
            </Button>
            <Button onClick={onSave} disabled={!isDirty}>
              <Save className="h-4 w-4 mr-2" />
              변경 저장
            </Button>
          </div>
        </div>
    </dialog>
  )
}

/** Individual parameter field renderer */
function ParameterField({
  param,
  value,
  onChange,
}: Readonly<{
  param: StrategyParameterSchema
  value: any
  onChange: (name: string, value: string | number | boolean) => void
}>) {
  const displayValue = value ?? param.default

  return (
    <div className="space-y-1.5">
      <Label htmlFor={param.name} className="flex items-center justify-between">
        <span className="text-sm">{param.label}</span>
        {param.description && (
          <span className="text-[11px] text-muted-foreground font-normal max-w-[50%] text-right">{param.description}</span>
        )}
      </Label>

      {param.type === 'number' && (
        <div className="flex items-center gap-2">
          <Input
            id={param.name}
            type="number"
            value={displayValue}
            onChange={(e) => onChange(param.name, Number.parseFloat(e.target.value))}
            min={param.min}
            max={param.max}
            step={param.step}
            className="font-mono text-sm"
          />
          {param.min != null && param.max != null && (
            <span className="text-[10px] text-muted-foreground whitespace-nowrap">
              {param.min} ~ {param.max}
            </span>
          )}
        </div>
      )}

      {param.type === 'text' && (
        <Input
          id={param.name}
          type="text"
          value={displayValue}
          onChange={(e) => onChange(param.name, e.target.value)}
          className="text-sm"
        />
      )}

      {param.type === 'select' && param.options && (
        <select
          id={param.name}
          value={displayValue}
          onChange={(e) => onChange(param.name, e.target.value)}
          className="w-full px-3 py-2 rounded-md border border-input bg-background text-foreground text-sm"
        >
          {param.options.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      )}

      {param.type === 'boolean' && (
        <label htmlFor={param.name} className="flex items-center gap-2 cursor-pointer">
          <input
            id={param.name}
            type="checkbox"
            checked={!!displayValue}
            onChange={(e) => onChange(param.name, e.target.checked)}
            className="h-4 w-4 rounded border-input"
          />
          <span className="text-sm text-muted-foreground">{displayValue ? '활성화' : '비활성화'}</span>
        </label>
      )}
    </div>
  )
}