'use client'

import { useState, useCallback, useMemo } from 'react'
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
} from '@dnd-kit/core'
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  rectSortingStrategy,
} from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { cn } from '@/lib/utils'
import { GripVertical, Eye, EyeOff, Settings2 } from 'lucide-react'
import { Button } from '@/components/ui/button'

const STORAGE_KEY = 'dashboard-widget-config'

export interface WidgetConfig {
  id: string
  visible: boolean
}

interface DashboardWidgetGridProps {
  widgets: { id: string; label: string; element: React.ReactNode; colSpan?: string }[]
  gridClassName?: string
}

function loadConfig(widgetIds: string[]): WidgetConfig[] {
  if (typeof window === 'undefined') return widgetIds.map(id => ({ id, visible: true }))
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const saved: WidgetConfig[] = JSON.parse(raw)
      // Merge with current widgets (handle added/removed widgets)
      const savedMap = new Map(saved.map(w => [w.id, w]))
      const merged = widgetIds.map(id => savedMap.get(id) ?? { id, visible: true })
      // Preserve saved order but ensure all current widgets exist
      const orderedIds = saved.map(s => s.id).filter(id => widgetIds.includes(id))
      const newIds = widgetIds.filter(id => !orderedIds.includes(id))
      const finalOrder = [...orderedIds, ...newIds]
      return finalOrder.map(id => merged.find(w => w.id === id)!).filter(Boolean)
    }
  } catch { /* ignore corrupted data */ }
  return widgetIds.map(id => ({ id, visible: true }))
}

function saveConfig(config: WidgetConfig[]) {
  if (typeof window !== 'undefined') {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(config))
  }
}

function SortableWidget({ id, children, isEditing }: { id: string; children: React.ReactNode; isEditing: boolean }) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id, disabled: !isEditing })

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    zIndex: isDragging ? 50 : undefined,
    opacity: isDragging ? 0.7 : 1,
  }

  return (
    <div ref={setNodeRef} style={style} className="relative group">
      {isEditing && (
        <div
          {...attributes}
          {...listeners}
          className="absolute -top-2 -left-2 z-10 bg-primary text-primary-foreground rounded p-1 cursor-grab active:cursor-grabbing opacity-0 group-hover:opacity-100 transition-opacity"
          aria-label="드래그하여 위치 변경"
        >
          <GripVertical className="h-3 w-3" />
        </div>
      )}
      {children}
    </div>
  )
}

export function DashboardWidgetGrid({ widgets, gridClassName }: DashboardWidgetGridProps) {
  const widgetIds = useMemo(() => widgets.map(w => w.id), [widgets])
  const [config, setConfig] = useState(() => loadConfig(widgetIds))
  const [isEditing, setIsEditing] = useState(false)

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  )

  const handleDragEnd = useCallback((event: DragEndEvent) => {
    const { active, over } = event
    if (!over || active.id === over.id) return

    setConfig(prev => {
      const oldIndex = prev.findIndex(w => w.id === active.id)
      const newIndex = prev.findIndex(w => w.id === over.id)
      const newConfig = arrayMove(prev, oldIndex, newIndex)
      saveConfig(newConfig)
      return newConfig
    })
  }, [])

  const toggleVisibility = useCallback((id: string) => {
    setConfig(prev => {
      const newConfig = prev.map(w => w.id === id ? { ...w, visible: !w.visible } : w)
      saveConfig(newConfig)
      return newConfig
    })
  }, [])

  const resetLayout = useCallback(() => {
    const defaultConfig = widgetIds.map(id => ({ id, visible: true }))
    setConfig(defaultConfig)
    saveConfig(defaultConfig)
  }, [widgetIds])

  const widgetMap = useMemo(() => new Map(widgets.map(w => [w.id, w])), [widgets])
  const orderedWidgets = config.map(c => ({ config: c, widget: widgetMap.get(c.id) })).filter(w => w.widget)

  return (
    <div>
      {/* Edit toggle */}
      <div className="flex items-center justify-end gap-2 mb-2">
        <Button
          variant="ghost"
          size="sm"
          className="h-7 text-xs gap-1"
          onClick={() => setIsEditing(v => !v)}
        >
          <Settings2 className="h-3.5 w-3.5" />
          {isEditing ? '완료' : '위젯 편집'}
        </Button>
      </div>

      {/* Visibility toggles in edit mode */}
      {isEditing && (
        <div className="flex flex-wrap items-center gap-2 mb-4 p-3 rounded-lg border bg-muted/30 animate-in fade-in slide-in-from-top-2 duration-200">
          <span className="text-xs text-muted-foreground mr-1">표시:</span>
          {orderedWidgets.map(({ config: c, widget: w }) => (
            <button
              key={c.id}
              onClick={() => toggleVisibility(c.id)}
              className={cn(
                'flex items-center gap-1 px-2 py-1 rounded text-xs transition-colors',
                c.visible ? 'bg-primary/10 text-primary' : 'bg-muted text-muted-foreground'
              )}
            >
              {c.visible ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
              {w!.label}
            </button>
          ))}
          <Button variant="ghost" size="sm" className="h-6 text-[10px] ml-auto" onClick={resetLayout}>
            초기화
          </Button>
        </div>
      )}

      {/* Sortable grid */}
      <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
        <SortableContext items={config.map(c => c.id)} strategy={rectSortingStrategy}>
          <div className={gridClassName}>
            {orderedWidgets.map(({ config: c, widget: w }) => {
              if (!c.visible && !isEditing) return null
              return (
                <SortableWidget key={c.id} id={c.id} isEditing={isEditing}>
                  <div className={cn(
                    !c.visible && isEditing && 'opacity-40 pointer-events-none',
                    w!.colSpan
                  )}>
                    {w!.element}
                  </div>
                </SortableWidget>
              )
            })}
          </div>
        </SortableContext>
      </DndContext>
    </div>
  )
}
