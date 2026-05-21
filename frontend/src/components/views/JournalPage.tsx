'use client'

import { useState, useMemo } from 'react'
import type { NoteItem } from '@/lib/api/client'
import {
  useNoteSummary,
  useNotes,
  useCreateNote,
  useTogglePinNote,
  useDeleteNote,
  useArchiveNote,
  useUpdateNote,
  useJournalEntries,
  useCreateJournalEntry,
  useDeleteJournalEntry,
  useUpdateJournalEntry,
  useStockNames,
} from '@/lib/hooks/use-queries'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Skeleton } from '@/components/ui/skeletons'
import { StockSymbolCombobox } from '@/components/trading/StockSymbolCombobox'
import { formatStockLabel } from '@/lib/utils'
import {
  BookOpen,
  Plus,
  Search,
  Pin,
  PinOff,
  Trash2,
  Archive,
  StickyNote,
  BarChart3,
  Lightbulb,
  FileText,
  Tag,
  X,
  ChevronDown,
  ChevronUp,
  ClipboardList,
  Loader2,
  TrendingUp,
  TrendingDown,
  Pencil,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { ErrorBoundary } from '@/components/errors/ErrorBoundary'
import type { JournalEntry } from '@/types/api-types'

// ==========================================
// Constants
// ==========================================

const NOTE_TYPES = [
  { value: 'stock', label: '종목', icon: BarChart3 },
  { value: 'trade', label: '거래', icon: FileText },
  { value: 'idea', label: '아이디어', icon: Lightbulb },
  { value: 'research', label: '리서치', icon: BookOpen },
  { value: 'chart', label: '차트', icon: BarChart3 },
  { value: 'order', label: '주문', icon: StickyNote },
  { value: 'alert', label: '알림', icon: StickyNote },
  { value: 'other', label: '기타', icon: StickyNote },
] as const

function typeColor(type: string): string {
  switch (type) {
    case 'stock': return 'bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-200 dark:border-blue-800'
    case 'trade': return 'bg-green-500/10 text-green-600 dark:text-green-400 border-green-200 dark:border-green-800'
    case 'idea': return 'bg-yellow-500/10 text-yellow-600 dark:text-yellow-400 border-yellow-200 dark:border-yellow-800'
    case 'research': return 'bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-200 dark:border-purple-800'
    case 'chart': return 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border-cyan-200 dark:border-cyan-800'
    default: return 'bg-muted text-muted-foreground border-border'
  }
}

// ==========================================
// Create Note Form
// ==========================================

function CreateNoteForm({ onSuccess }: { onSuccess: () => void }) {
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [noteType, setNoteType] = useState('other')
  const [symbol, setSymbol] = useState('')
  const [tagInput, setTagInput] = useState('')
  const [tags, setTags] = useState<string[]>([])

  const createMutation = useCreateNote({
    onSuccess: () => {
      toast.success('노트가 생성되었습니다')
      setTitle('')
      setContent('')
      setNoteType('other')
      setSymbol('')
      setTags([])
      onSuccess()
    },
    onError: () => toast.error('노트 생성 실패'),
  })

  const addTag = () => {
    const t = tagInput.trim()
    if (t && !tags.includes(t)) {
      setTags([...tags, t])
      setTagInput('')
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Plus className="h-5 w-5" />
          새 노트
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Input
            placeholder="제목"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={200}
          />
          <StockSymbolCombobox
            data-testid="journal-note-symbol"
            value={symbol}
            onChange={setSymbol}
            placeholder="종목 (선택사항, 예: 005930)"
          />
          <select
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            value={noteType}
            onChange={(e) => setNoteType(e.target.value)}
          >
            {NOTE_TYPES.map((t) => (
              <option key={t.value} value={t.value}>{t.label}</option>
            ))}
          </select>
        </div>

        <textarea
          className="flex min-h-[120px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          placeholder="노트 내용을 작성하세요…"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          maxLength={10000}
        />

        {/* Tags */}
        <div className="flex items-center gap-2 flex-wrap">
          <Tag className="h-4 w-4 text-muted-foreground" />
          {tags.map((t) => (
            <Badge key={t} variant="secondary" className="flex items-center gap-1">
              {t}
              <X className="h-3 w-3 cursor-pointer" onClick={() => setTags(tags.filter((x) => x !== t))} />
            </Badge>
          ))}
          <Input
            className="w-32 h-7 text-xs"
            placeholder="태그 추가…"
            value={tagInput}
            onChange={(e) => setTagInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addTag() } }}
          />
        </div>

        <Button
          onClick={() => createMutation.mutate({
            title,
            content,
            note_type: noteType,
            symbol: symbol || undefined,
            tags: tags.length > 0 ? tags : undefined,
          })}
          disabled={!title.trim() || !content.trim() || createMutation.isPending}
        >
          {createMutation.isPending ? '저장 중…' : '노트 저장'}
        </Button>
      </CardContent>
    </Card>
  )
}

// ==========================================
// Note Card
// ==========================================

function NoteCard({
  note,
  onPin,
  onDelete,
  onArchive,
  onUpdate,
  isPinning,
  isDeleting,
  isArchiving,
  isUpdating,
  stockNames,
}: {
  note: NoteItem
  onPin: (id: number) => void
  onDelete: (id: number) => void
  onArchive: (id: number) => void
  onUpdate: (id: number, data: { title?: string; content?: string }) => void
  isPinning?: boolean
  isDeleting?: boolean
  isArchiving?: boolean
  isUpdating?: boolean
  stockNames?: Record<string, string>
}) {
  const [expanded, setExpanded] = useState(false)
  const [editing, setEditing] = useState(false)
  const [editTitle, setEditTitle] = useState(note.title)
  const [editContent, setEditContent] = useState(note.content)
  const isLong = note.content.length > 200

  return (
    <Card className={`border-l-4 ${note.is_pinned ? 'border-l-yellow-500' : 'border-l-transparent'}`}>
      <CardContent className="pt-4 space-y-2">
        <div className="flex items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-semibold text-sm truncate">{note.title}</h3>
              <Badge variant="outline" className={`text-xs ${typeColor(note.note_type)}`}>
                {note.note_type}
              </Badge>
              {note.symbol && (
                <Badge variant="secondary" className="text-xs">{formatStockLabel(stockNames?.[note.symbol], note.symbol)}</Badge>
              )}
              {note.is_pinned && <Pin className="h-3 w-3 text-yellow-500" />}
            </div>
            <p className="text-xs text-muted-foreground mt-1">
              {note.created_at ? new Date(note.created_at).toLocaleString('ko-KR') : '--'}
            </p>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => { setEditing(true); setEditTitle(note.title); setEditContent(note.content) }} disabled={editing} aria-label="수정">
              <Pencil className="h-3.5 w-3.5" />
            </Button>
            <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => onPin(note.note_id)} disabled={isPinning} aria-label={note.is_pinned ? '고정 해제' : '고정'}>
              {isPinning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : note.is_pinned ? <PinOff className="h-3.5 w-3.5" /> : <Pin className="h-3.5 w-3.5" />}
            </Button>
            <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => onArchive(note.note_id)} disabled={isArchiving} aria-label="보관">
              {isArchiving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Archive className="h-3.5 w-3.5" />}
            </Button>
            <Button variant="ghost" size="icon" className="h-7 w-7 text-destructive" onClick={() => onDelete(note.note_id)} disabled={isDeleting} aria-label="노트 삭제">
              {isDeleting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Trash2 className="h-3.5 w-3.5" />}
            </Button>
          </div>
        </div>

        {/* Content */}
        {editing ? (
          <div className="space-y-2">
            <Input value={editTitle} onChange={(e) => setEditTitle(e.target.value)} placeholder="제목" className="text-sm" />
            <textarea
              value={editContent}
              onChange={(e) => setEditContent(e.target.value)}
              className="w-full min-h-[80px] p-2 text-sm border rounded-md bg-background resize-y"
              placeholder="내용"
            />
            <div className="flex gap-1.5">
              <Button size="sm" className="text-xs h-7" disabled={isUpdating} onClick={() => { onUpdate(note.note_id, { title: editTitle, content: editContent }); setEditing(false) }}>
                {isUpdating ? <Loader2 className="h-3 w-3 mr-1 animate-spin" /> : null}저장
              </Button>
              <Button variant="ghost" size="sm" className="text-xs h-7" onClick={() => setEditing(false)}>취소</Button>
            </div>
          </div>
        ) : (
          <div className="text-sm whitespace-pre-wrap">
            {expanded || !isLong ? note.content : `${note.content.slice(0, 200)}…`}
          </div>
        )}
        {isLong && (
          <Button variant="ghost" size="sm" className="text-xs h-6" onClick={() => setExpanded(!expanded)}>
            {expanded ? <><ChevronUp className="h-3 w-3 mr-1" />접기</> : <><ChevronDown className="h-3 w-3 mr-1" />더 보기</>}
          </Button>
        )}

        {/* Tags */}
        {note.tags.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap">
            <Tag className="h-3 w-3 text-muted-foreground" />
            {note.tags.map((t) => (
              <Badge key={t} variant="outline" className="text-xs">{t}</Badge>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

// ==========================================
// Trade Journal Tab (매매 일지)
// ==========================================

function TradeJournalTab() {
  const [showCreate, setShowCreate] = useState(false)
  const [editEntry, setEditEntry] = useState<JournalEntry | null>(null)
  const [editNotes, setEditNotes] = useState('')
  const [editStatus, setEditStatus] = useState('')
  const [editRealizedPnl, setEditRealizedPnl] = useState('')
  const [symbol, setSymbol] = useState('')
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY')
  const [quantity, setQuantity] = useState('')
  const [price, setPrice] = useState('')
  const [strategy, setStrategy] = useState('')
  const [notes, setNotes] = useState('')

  const { data, isPending, isError, refetch } = useJournalEntries()
  const createMutation = useCreateJournalEntry()
  const deleteMutation = useDeleteJournalEntry()
  const updateMutation = useUpdateJournalEntry()

  const openEditForm = (entry: JournalEntry) => {
    setEditEntry(entry)
    setEditNotes(entry.notes ?? '')
    setEditStatus(entry.status)
    setEditRealizedPnl(entry.realized_pnl != null ? String(entry.realized_pnl) : '')
  }

  const handleUpdate = () => {
    if (!editEntry) return
    updateMutation.mutate(
      {
        entryId: editEntry.entry_id,
        data: {
          notes: editNotes || undefined,
          status: editStatus || undefined,
          realized_pnl: editRealizedPnl ? parseFloat(editRealizedPnl) : undefined,
        },
      },
      {
        onSuccess: () => {
          toast.success('매매 기록이 수정되었습니다')
          setEditEntry(null)
        },
        onError: () => toast.error('매매 기록 수정 실패'),
      },
    )
  }

  const entrySymbols = useMemo(() => {
    const syms = new Set<string>()
    ;(data?.entries ?? []).forEach((e) => e.symbol && syms.add(e.symbol))
    return Array.from(syms)
  }, [data])
  const { data: entryStockNames } = useStockNames(entrySymbols)

  const handleCreate = () => {
    if (!symbol || !quantity || !price || !strategy) {
      const missing: string[] = []
      if (!symbol) missing.push('종목코드')
      if (!quantity) missing.push('수량')
      if (!price) missing.push('가격')
      if (!strategy) missing.push('전략')
      toast.error(`필수 항목을 입력해주세요: ${missing.join(', ')}`)
      return
    }
    createMutation.mutate(
      {
        symbol,
        side,
        quantity: parseInt(quantity, 10),
        price: parseFloat(price),
        strategy,
        notes: notes || undefined,
      },
      {
        onSuccess: () => {
          toast.success('매매 일지가 기록되었습니다')
          setSymbol('')
          setQuantity('')
          setPrice('')
          setStrategy('')
          setNotes('')
          setShowCreate(false)
        },
        onError: () => toast.error('매매 일지 기록 실패'),
      }
    )
  }

  const entries = data?.entries ?? []

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">총 {data?.total ?? 0}건의 매매 기록</p>
        <Button onClick={() => setShowCreate(!showCreate)} size="sm">
          <Plus className="h-4 w-4 mr-1" />
          기록 추가
        </Button>
      </div>

      {/* Create form */}
      {showCreate && (
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">새 매매 기록</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <StockSymbolCombobox
                data-testid="journal-trade-symbol"
                value={symbol}
                onChange={setSymbol}
                placeholder="종목코드 (예: 005930)"
              />
              <select
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                value={side}
                onChange={(e) => setSide(e.target.value as 'BUY' | 'SELL')}
              >
                <option value="BUY">매수</option>
                <option value="SELL">매도</option>
              </select>
              <Input
                placeholder="수량"
                type="number"
                min="1"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
              <Input
                placeholder="가격"
                type="number"
                min="0"
                step="0.01"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
              />
            </div>
            <Input
              placeholder="전략 (예: RSI 역추세)"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
            />
            <textarea
              className="flex min-h-[80px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              placeholder="메모 (선택사항)"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
            <div className="flex gap-2">
              <Button onClick={handleCreate} disabled={createMutation.isPending || !symbol || !quantity || !price || !strategy}>
                {createMutation.isPending ? '저장 중…' : '기록 저장'}
              </Button>
              <Button variant="ghost" onClick={() => setShowCreate(false)}>취소</Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Loading / Error / Empty / List */}
      {isPending ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      ) : isError ? (
        <Card>
          <CardContent className="py-12 text-center">
            <X className="h-10 w-10 mx-auto text-destructive/60 mb-3" />
            <p className="font-medium text-destructive mb-2">매매 기록을 불러오지 못했습니다</p>
            <Button variant="outline" onClick={() => refetch()}>다시 시도</Button>
          </CardContent>
        </Card>
      ) : entries.length === 0 ? (
        <Card>
          <CardContent className="py-16 text-center">
            <ClipboardList className="h-12 w-12 mx-auto text-muted-foreground mb-4" />
            <h3 className="text-lg font-semibold mb-2">매매 기록이 없습니다</h3>
            <p className="text-muted-foreground mb-4">거래를 기록하고 투자 복기를 시작하세요.</p>
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4 mr-2" />첫 기록 추가
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="divide-y divide-border rounded-lg border">
          {entries.map((e) => (
            <div
              key={e.entry_id}
              className="flex items-center justify-between gap-4 px-4 py-3 hover:bg-muted/50 transition-colors"
            >
              <div className="flex items-center gap-3 min-w-0">
                {e.side === 'BUY' ? (
                  <TrendingUp className="h-5 w-5 text-red-500 flex-shrink-0" />
                ) : (
                  <TrendingDown className="h-5 w-5 text-blue-500 flex-shrink-0" />
                )}
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-medium text-sm">{formatStockLabel(entryStockNames?.[e.symbol], e.symbol)}</span>
                    <Badge variant={e.side === 'BUY' ? 'destructive' : 'default'} className="text-xs">
                      {e.side === 'BUY' ? '매수' : '매도'}
                    </Badge>
                    <span className="text-xs text-muted-foreground">
                      {e.quantity.toLocaleString()}주 × W{e.price.toLocaleString()}
                    </span>
                    <Badge variant="outline" className="text-xs">{e.strategy}</Badge>
                  </div>
                  {e.notes && (
                    <p className="text-xs text-muted-foreground mt-0.5 truncate">{e.notes}</p>
                  )}
                  {e.realized_pnl != null && (
                    <span className={`text-xs font-medium ${e.realized_pnl >= 0 ? 'text-red-600 dark:text-red-400' : 'text-blue-600 dark:text-blue-400'}`}>
                      P&L: W{e.realized_pnl.toLocaleString()}
                      {e.pnl_percentage != null && ` (${e.pnl_percentage > 0 ? '+' : ''}${Number(e.pnl_percentage).toFixed(2)}%)`}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <span className="text-xs text-muted-foreground whitespace-nowrap">
                  {new Date(e.timestamp).toLocaleDateString('ko-KR')}
                </span>
                <Badge variant="outline" className="text-xs">{e.status}</Badge>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 w-7 p-0"
                  onClick={() => openEditForm(e)}
                >
                  <Pencil className="h-4 w-4 text-muted-foreground" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 w-7 p-0"
                  disabled={deleteMutation.isPending}
                  onClick={() => {
                    if (confirm('이 매매 기록을 삭제하시겠습니까?')) {
                      deleteMutation.mutate(e.entry_id, {
                        onSuccess: () => toast.success('삭제되었습니다'),
                        onError: () => toast.error('삭제 실패'),
                      })
                    }
                  }}
                >
                  {deleteMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4 text-muted-foreground" />}
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {editEntry && (
        <Card className="p-4 mt-4 space-y-3 border-primary/50">
          <div className="flex items-center justify-between">
            <h4 className="font-semibold text-sm">매매 기록 수정 -- {formatStockLabel(entryStockNames?.[editEntry.symbol], editEntry.symbol)}</h4>
            <Button variant="ghost" size="sm" onClick={() => setEditEntry(null)}>취소</Button>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label className="text-xs">상태</Label>
              <Select value={editStatus} onValueChange={setEditStatus}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="OPEN">OPEN</SelectItem>
                  <SelectItem value="CLOSED">CLOSED</SelectItem>
                  <SelectItem value="CANCELLED">CANCELLED</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label className="text-xs">실현 손익</Label>
              <Input type="number" value={editRealizedPnl} onChange={ev => setEditRealizedPnl(ev.target.value)} placeholder="실현 손익" />
            </div>
          </div>
          <div>
            <Label className="text-xs">메모</Label>
            <Input value={editNotes} onChange={ev => setEditNotes(ev.target.value)} placeholder="메모" />
          </div>
          <Button size="sm" onClick={handleUpdate} disabled={updateMutation.isPending}>
            {updateMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
            저장
          </Button>
        </Card>
      )}
    </div>
  )
}

// ==========================================
// Main Page
// ==========================================

export default function JournalPage() {
  return (
    <ErrorBoundary name="JournalPage">
      <JournalContent />
    </ErrorBoundary>
  )
}

function JournalContent() {
  const [search, setSearch] = useState('')
  const [filterType, setFilterType] = useState<string | null>(null)
  const [showCreate, setShowCreate] = useState(false)
  const [activeTab, setActiveTab] = useState('notes')

  // Queries (centralized hooks)
  const summaryQuery = useNoteSummary()
  const notesQuery = useNotes(search, filterType)

  // Mutations (centralized hooks with self-invalidation)
  const pinMutation = useTogglePinNote()
  const deleteMutation = useDeleteNote({
    onSuccess: () => toast.success('노트가 삭제되었습니다'),
    onError: () => toast.error('노트 삭제 실패'),
  })
  const archiveMutation = useArchiveNote({
    onSuccess: () => toast.success('노트가 보관되었습니다'),
  })
  const updateNoteMutation = useUpdateNote({
    onSuccess: () => toast.success('노트가 수정되었습니다'),
    onError: () => toast.error('노트 수정 실패'),
  })

  const summary = summaryQuery.data
  const notes = notesQuery.data?.items ?? []
  const total = notesQuery.data?.total ?? 0

  const noteSymbols = useMemo(() => {
    const syms = new Set<string>()
    notes.forEach((n) => n.symbol && syms.add(n.symbol))
    return Array.from(syms)
  }, [notes])
  const { data: noteStockNames } = useStockNames(noteSymbols)

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="journal-page">
      {/* Header */}
      <div className="flex items-center justify-between" data-testid="journal-header">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight flex items-center gap-2">
            <BookOpen className="h-5 w-5 sm:h-6 sm:w-6" />
            투자 일지
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5">
            거래 아이디어, 시장 리서치, 매매 기록을 관리하세요
          </p>
        </div>
      </div>

      {/* Tab navigation */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-4 sm:space-y-6">
        <TabsList className="w-full justify-start overflow-x-auto overflow-y-hidden scrollbar-thin">
          <TabsTrigger value="notes" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3" data-testid="journal-tab-notes">
            <StickyNote className="h-3.5 w-3.5 sm:h-4 sm:w-4" /> <span>노트</span>
          </TabsTrigger>
          <TabsTrigger value="trades" className="flex items-center gap-1 shrink-0 text-xs sm:text-sm px-2 sm:px-3" data-testid="journal-tab-trades">
            <ClipboardList className="h-3.5 w-3.5 sm:h-4 sm:w-4" /> <span>매매 일지</span>
          </TabsTrigger>
        </TabsList>

        {/* Notes Tab (existing) */}
        <TabsContent value="notes" className="space-y-6">
          <div className="flex items-center justify-end">
            <Button onClick={() => setShowCreate(!showCreate)} className="flex items-center gap-2" data-testid="journal-create-note">
              <Plus className="h-4 w-4" />
              새 노트
            </Button>
          </div>

      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {summaryQuery.isLoading ? (
          [...Array(4)].map((_, i) => (
            <Card key={i}><CardContent className="pt-6"><Skeleton className="h-10 w-full" /></CardContent></Card>
          ))
        ) : summaryQuery.isError ? (
          [...Array(4)].map((_, i) => (
            <Card key={i}>
              <CardContent className="pt-6 text-center">
                <p className="text-lg font-bold text-destructive">--</p>
                <p className="text-xs text-destructive/70">로드 실패</p>
              </CardContent>
            </Card>
          ))
        ) : (
          <>
            <Card>
              <CardContent className="pt-6 text-center">
                <p className="text-2xl font-bold">{summary?.total ?? 0}</p>
                <p className="text-sm text-muted-foreground">총 노트 수</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-6 text-center">
                <p className="text-2xl font-bold">{summary?.pinned ?? 0}</p>
                <p className="text-sm text-muted-foreground">고정됨</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-6 text-center">
                <p className="text-2xl font-bold">{summary?.by_type?.['trade'] ?? 0}</p>
                <p className="text-sm text-muted-foreground">거래 노트</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-6 text-center">
                <p className="text-2xl font-bold">{summary?.by_type?.['idea'] ?? 0}</p>
                <p className="text-sm text-muted-foreground">아이디어</p>
              </CardContent>
            </Card>
          </>
        )}
      </div>

      {/* Create Form (Collapsible) */}
      {showCreate && (
        <CreateNoteForm onSuccess={() => { /* hook self-invalidates ['notes'] */ }} />
      )}

      {/* Filters */}
      <div className="flex items-center gap-3 flex-wrap">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="노트 검색…"
            className="pl-10"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            data-testid="journal-search"
          />
        </div>
        <div className="flex items-center gap-1.5 flex-wrap">
          <Button
            variant={filterType === null ? 'default' : 'outline'}
            size="sm"
            onClick={() => setFilterType(null)}
            data-testid="note-filter-all"
          >
            전체
          </Button>
          {NOTE_TYPES.slice(0, 5).map((t) => (
            <Button
              key={t.value}
              variant={filterType === t.value ? 'default' : 'outline'}
              size="sm"
              onClick={() => setFilterType(filterType === t.value ? null : t.value)}
            >
              {t.label}
            </Button>
          ))}
        </div>
      </div>

      {/* Notes List */}
      {notesQuery.isLoading ? (
        <div className="space-y-3">
          {[...Array(5)].map((_, i) => (
            <Skeleton key={i} className="h-28 w-full rounded-lg" />
          ))}
        </div>
      ) : notesQuery.isError ? (
        <Card>
          <CardContent className="py-16 text-center">
            <X className="h-10 w-10 mx-auto text-destructive/60 mb-3" />
            <p className="font-medium text-destructive mb-2">노트를 불러오지 못했습니다</p>
            <p className="text-sm text-muted-foreground mb-4">연결 상태를 확인하고 다시 시도해 주세요.</p>
            <Button variant="outline" onClick={() => notesQuery.refetch()}>
              다시 시도
            </Button>
          </CardContent>
        </Card>
      ) : notes.length === 0 ? (
        <Card>
          <CardContent className="py-16 text-center">
            <BookOpen className="h-12 w-12 mx-auto text-muted-foreground mb-4" />
            <h3 className="text-lg font-semibold mb-2">노트가 없습니다</h3>
            <p className="text-muted-foreground mb-4">
              거래 아이디어, 리서치, 전략 노트를 기록해 보세요.
            </p>
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4 mr-2" />
              첫 노트 작성하기
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-muted-foreground">총 {total}개 노트</p>
          {notes.map((note) => (
            <NoteCard
              key={note.note_id}
              note={note}
              stockNames={noteStockNames}
              isPinning={pinMutation.isPending}
              isDeleting={deleteMutation.isPending}
              isArchiving={archiveMutation.isPending}
              isUpdating={updateNoteMutation.isPending}
              onPin={(id) => pinMutation.mutate(id)}
              onDelete={(id) => {
                if (confirm('이 노트를 삭제하시겠습니까? 이 작업은 되돌릴 수 없습니다.')) {
                  deleteMutation.mutate(id)
                }
              }}
              onArchive={(id) => archiveMutation.mutate(id)}
              onUpdate={(id, data) => updateNoteMutation.mutate({ noteId: id, data })}
            />
          ))}
        </div>
      )}
        </TabsContent>

        {/* Trade Journal Tab (매매 일지) */}
        <TabsContent value="trades">
          <TradeJournalTab />
        </TabsContent>
      </Tabs>
    </div>
  )
}
