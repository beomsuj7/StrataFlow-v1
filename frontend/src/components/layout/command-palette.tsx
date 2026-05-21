/**
 * Command Palette (Command Center)
 * 
 * Keyboard-first navigation for professional traders
 * Cmd+K (Mac) / Ctrl+K (Windows) to open
 * 
 * Features:
 * - Symbol search
 * - Screen navigation
 * - Quick actions (order execution, bot control)
 */

'use client';

import { useEffect, useState, useCallback, useMemo } from 'react';
import { useRouter } from 'next/navigation';
import { useQueryClient } from '@tanstack/react-query';
import { stockApi, tradingApi, newsSearchApi } from '@/lib/api/client';
import { useStartBot, useStopBot } from '@/lib/hooks/use-queries';
import { useTradingStore } from '@/stores/trading-store';
import toast from 'react-hot-toast';
import { Command } from 'cmdk';
import {
  Search,
  LayoutDashboard,
  TrendingUp,
  Sparkles,
  Bot,
  Briefcase,
  Settings,
  Activity,
  BarChart3,
  FileText,
  AlertCircle,
  Play,
  Square,
  RefreshCw,
  Loader2,
} from 'lucide-react';
import { cn, formatStockLabel } from '@/lib/utils';
import { Dialog, DialogContent } from '@/components/ui/dialog';
import type { SearchResult } from '@/types/api-types';

interface CommandItem {
  id: string;
  label: string;
  description?: string;
  icon?: React.ComponentType<{ className?: string }>;
  keywords?: string[];
  onSelect: () => void;
  group: 'navigation' | 'actions' | 'symbols';
}

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CommandPalette({ open, onOpenChange }: CommandPaletteProps) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const setSelectedSymbol = useTradingStore((state) => state.setSelectedSymbol);
  const startBotMutation = useStartBot();
  const stopBotMutation = useStopBot();
  const [search, setSearch] = useState('');
  const [symbolResults, setSymbolResults] = useState<SearchResult[]>([]);
  const [symbolLoading, setSymbolLoading] = useState(false);
  const [globalResults, setGlobalResults] = useState<Array<{
    doc_type: string;
    id: string;
    title: string;
    snippet: string;
    symbol?: string;
    timestamp?: string;
    score: number;
    url?: string;
  }>>([]);
  const [globalLoading, setGlobalLoading] = useState(false);

  // Debounced symbol search + global ES search
  useEffect(() => {
    if (!search || search.length < 1) {
      setSymbolResults([]);
      setGlobalResults([]);
      return;
    }

    const timer = setTimeout(async () => {
      setSymbolLoading(true);
      setGlobalLoading(true);
      try {
        const [symbols, global] = await Promise.allSettled([
          stockApi.search(search, 6),
          newsSearchApi.globalSearch(search, { size: 5 }),
        ]);
        setSymbolResults(symbols.status === 'fulfilled' ? symbols.value : []);
        setGlobalResults(global.status === 'fulfilled' ? global.value.results : []);
      } catch {
        setSymbolResults([]);
        setGlobalResults([]);
      } finally {
        setSymbolLoading(false);
        setGlobalLoading(false);
      }
    }, 300);

    return () => clearTimeout(timer);
  }, [search]);

  // Action handlers with API integration
  const handleStartBot = useCallback(async () => {
    try {
      toast.loading('트레이딩 봇 시작 중...', { id: 'bot-start' });
      const result = await startBotMutation.mutateAsync();
      toast.success(result.message || '트레이딩 봇이 시작되었습니다', { id: 'bot-start' });
      onOpenChange(false);
    } catch (error) {
      toast.error(`봇 시작 실패: ${(error as Error).message}`, { id: 'bot-start' });
    }
  }, [onOpenChange, startBotMutation]);

  const handleStopBot = useCallback(async () => {
    try {
      toast.loading('트레이딩 봇 중지 중...', { id: 'bot-stop' });
      const result = await stopBotMutation.mutateAsync();
      toast.success(result.message || '트레이딩 봇이 중지되었습니다', { id: 'bot-stop' });
      onOpenChange(false);
    } catch (error) {
      toast.error(`봇 중지 실패: ${(error as Error).message}`, { id: 'bot-stop' });
    }
  }, [onOpenChange, stopBotMutation]);

  const handleRefreshData = useCallback(async () => {
    try {
      toast.loading('모든 데이터 새로고침 중...', { id: 'refresh' });
      await queryClient.invalidateQueries();
      toast.success('데이터 새로고침 완료', { id: 'refresh' });
      onOpenChange(false);
    } catch (error) {
      toast.error(`데이터 새로고침 실패: ${(error as Error).message}`, { id: 'refresh' });
    }
  }, [queryClient, onOpenChange]);

  const handleEmergencyStop = useCallback(async () => {
    const confirmed = confirm(
      '[WARN] 긴급 정지\n\n다음 작업이 즉시 실행됩니다:\n- 트레이딩 봇 즉시 정지\n\n[WARN] 오픈 포지션과 대기 주문은 수동으로 관리해야 합니다.\n\n정말 실행하시겠습니까?'
    );
    
    if (!confirmed) {
      onOpenChange(false);
      return;
    }

    try {
      toast.loading('긴급 정지 실행 중...', { id: 'emergency' });

      // 1. Stop bot
      await stopBotMutation.mutateAsync();

      // 2. Attempt to cancel pending orders (best-effort)
      try {
        const pendingOrders = await tradingApi.getOrders({ status: 'PENDING', limit: 100 });
        await Promise.allSettled(
          pendingOrders.map((order) => tradingApi.cancelOrder(order.id))
        );
      } catch {
        // Best-effort -- don't block emergency stop if order cancel fails
      }

      toast.success('긴급 정지 완료 -- 대기 주문 취소 시도됨', { id: 'emergency', duration: 5000 });
      await queryClient.invalidateQueries();
      onOpenChange(false);
    } catch (error) {
      toast.error(`긴급 정지 실패: ${(error as Error).message}`, { id: 'emergency' });
    }
  }, [queryClient, onOpenChange, stopBotMutation]);

  // Navigation items
  const navigationItems: CommandItem[] = [
    {
      id: 'nav-dashboard',
      label: '대시보드',
      description: '개요 및 분석',
      icon: LayoutDashboard,
      keywords: ['home', 'overview', 'main'],
      onSelect: () => {
        router.push('/dashboard');
        onOpenChange(false);
      },
      group: 'navigation',
    },
    {
      id: 'nav-terminal',
      label: '터미널',
      description: '실시간 시세, 차트, 주문, 포지션',
      icon: TrendingUp,
      keywords: ['price', 'chart', 'quote', 'ticker', 'order', 'buy', 'sell', 'position', 'market', 'trading'],
      onSelect: () => {
        router.push('/terminal');
        onOpenChange(false);
      },
      group: 'navigation',
    },
    {
      id: 'nav-intelligence',
      label: '인텔리전스',
      description: 'AI 분석, 뉴스, 스캐너',
      icon: Sparkles,
      keywords: ['ai', 'news', 'scanner', 'intelligence', 'analysis', 'sentiment'],
      onSelect: () => {
        router.push('/intelligence');
        onOpenChange(false);
      },
      group: 'navigation',
    },
    {
      id: 'nav-strategy',
      label: '전략',
      description: '봇 설정 및 백테스트',
      icon: Bot,
      keywords: ['bot', 'algorithm', 'backtest', 'strategy'],
      onSelect: () => {
        router.push('/strategy');
        onOpenChange(false);
      },
      group: 'navigation',
    },
    {
      id: 'nav-portfolio',
      label: '포트폴리오',
      description: '계좌 및 포지션',
      icon: Briefcase,
      keywords: ['account', 'balance', 'holdings'],
      onSelect: () => {
        router.push('/portfolio');
        onOpenChange(false);
      },
      group: 'navigation',
    },
    {
      id: 'nav-settings',
      label: '설정',
      description: '앱 환경 설정',
      icon: Settings,
      keywords: ['config', 'preferences'],
      onSelect: () => {
        router.push('/settings');
        onOpenChange(false);
      },
      group: 'navigation',
    },
  ];

  // Quick actions
  const actionItems: CommandItem[] = [
    {
      id: 'action-start-bot',
      label: '트레이딩 봇 시작',
      description: '자동 거래 재개',
      icon: Play,
      keywords: ['bot', 'start', 'resume', 'run'],
      onSelect: handleStartBot,
      group: 'actions',
    },
    {
      id: 'action-stop-bot',
      label: '트레이딩 봇 정지',
      description: '자동 거래 일시중지',
      icon: Square,
      keywords: ['bot', 'stop', 'pause', 'halt'],
      onSelect: handleStopBot,
      group: 'actions',
    },
    {
      id: 'action-refresh',
      label: '데이터 새로고침',
      description: '모든 시장 데이터 재로드',
      icon: RefreshCw,
      keywords: ['refresh', 'reload', 'update'],
      onSelect: handleRefreshData,
      group: 'actions',
    },
    {
      id: 'action-panic',
      label: '긴급 전체 매도',
      description: '모든 포지션 즉시 청산',
      icon: AlertCircle,
      keywords: ['panic', 'emergency', 'sell', 'close'],
      onSelect: handleEmergencyStop,
      group: 'actions',
    },
  ];

  const allItems = [...navigationItems, ...actionItems];

  // Symbol selection: set symbol in store and navigate to terminal
  const handleSymbolSelect = useCallback((symbol: string, name?: string) => {
    setSelectedSymbol(symbol);
    router.push('/terminal');
    onOpenChange(false);
    toast.success(`${formatStockLabel(name, symbol)} 선택됨`);
  }, [setSelectedSymbol, router, onOpenChange]);

  // Keyboard shortcut handler
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.key === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        onOpenChange(!open);
      }
    };

    document.addEventListener('keydown', down);
    return () => document.removeEventListener('keydown', down);
  }, [open, onOpenChange]);

  // Reset search when closed
  useEffect(() => {
    if (!open) {
      setSearch('');
      setSymbolResults([]);
      setGlobalResults([]);
    }
  }, [open]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid="command-palette" className="overflow-hidden p-0 shadow-lg max-w-2xl">
        <Command className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-group]:not([hidden])_~[cmdk-group]]:pt-0 [&_[cmdk-group]]:px-2 [&_[cmdk-input-wrapper]_svg]:h-5 [&_[cmdk-input-wrapper]_svg]:w-5 [&_[cmdk-input]]:h-12 [&_[cmdk-item]]:px-2 [&_[cmdk-item]]:py-3 [&_[cmdk-item]_svg]:h-5 [&_[cmdk-item]_svg]:w-5">
          <div className="flex items-center border-b px-3">
            <Search className="mr-2 h-4 w-4 shrink-0 opacity-50" />
            <Command.Input
              placeholder="명령어 입력 또는 검색..."
              aria-label="명령어 입력 또는 검색"
              value={search}
              onValueChange={setSearch}
              className="flex h-11 w-full rounded-md bg-transparent py-3 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-50"
            />
            <kbd className="pointer-events-none ml-auto inline-flex h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium text-muted-foreground opacity-100">
              <span className="text-xs">ESC</span>
            </kbd>
          </div>
          <Command.List className="max-h-[400px] overflow-y-auto overflow-x-hidden p-2">
            <Command.Empty className="py-6 text-center text-sm text-muted-foreground">
              검색 결과가 없습니다.
            </Command.Empty>

            {/* Symbol Search Results */}
            {(symbolResults.length > 0 || symbolLoading) && (
              <Command.Group heading="종목" className="[&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {symbolLoading && symbolResults.length === 0 && (
                  <div className="flex items-center justify-center py-4 text-sm text-muted-foreground">
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    종목 검색 중...
                  </div>
                )}
                {symbolResults.map((result) => (
                  <Command.Item
                    key={`symbol-${result.symbol}`}
                    value={`${result.symbol} ${result.name} ${result.market}`}
                    onSelect={() => handleSymbolSelect(result.symbol, result.name)}
                    className="relative flex cursor-pointer select-none items-center rounded-md px-2 py-2.5 text-sm outline-none aria-selected:bg-accent aria-selected:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 hover:bg-accent"
                  >
                    <BarChart3 className="mr-3 h-4 w-4 text-primary" />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-bold">{result.name}</span>
                        <span className="text-xs px-1.5 py-0.5 rounded bg-muted text-muted-foreground">{result.market}</span>
                      </div>
                      <div className="text-xs text-muted-foreground font-mono truncate">
                        {formatStockLabel(result.name, result.symbol)}
                      </div>
                    </div>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {/* Global ES Search Results */}
            {(globalResults.length > 0 || globalLoading) && (
              <Command.Group heading="전체 검색" className="[&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
                {globalLoading && globalResults.length === 0 && (
                  <div className="flex items-center justify-center py-4 text-sm text-muted-foreground">
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    검색 중...
                  </div>
                )}
                {globalResults.map((hit) => (
                  <Command.Item
                    key={`global-${hit.doc_type}-${hit.id}`}
                    value={`${hit.title} ${hit.snippet} ${hit.doc_type}`}
                    onSelect={() => {
                      if (hit.doc_type === 'news' && hit.url) {
                        window.open(hit.url, '_blank', 'noopener');
                      } else if (hit.doc_type === 'journal') {
                        router.push('/strategy');
                      }
                      onOpenChange(false);
                    }}
                    className="relative flex cursor-pointer select-none items-center rounded-md px-2 py-2.5 text-sm outline-none aria-selected:bg-accent aria-selected:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 hover:bg-accent"
                  >
                    {hit.doc_type === 'news' ? (
                      <FileText className="mr-3 h-4 w-4 text-blue-500" />
                    ) : (
                      <Activity className="mr-3 h-4 w-4 text-emerald-500" />
                    )}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium truncate">{hit.title}</span>
                        <span className="text-[10px] px-1 py-0.5 rounded bg-muted text-muted-foreground shrink-0">
                          {hit.doc_type === 'news' ? '뉴스' : '매매일지'}
                        </span>
                      </div>
                      {hit.snippet && (
                        <div className="text-xs text-muted-foreground truncate" dangerouslySetInnerHTML={{ __html: hit.snippet }} />
                      )}
                    </div>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {/* Navigation Group */}
            <Command.Group heading="탐색" className="[&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
              {navigationItems.map((item) => {
                const Icon = item.icon;
                return (
                  <Command.Item
                    key={item.id}
                    value={`${item.label} ${item.description} ${item.keywords?.join(' ')}`}
                    onSelect={item.onSelect}
                    className="relative flex cursor-pointer select-none items-center rounded-md px-2 py-2.5 text-sm outline-none aria-selected:bg-accent aria-selected:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 hover:bg-accent"
                  >
                    {Icon && <Icon className="mr-3 h-4 w-4" />}
                    <div className="flex-1">
                      <div className="font-medium">{item.label}</div>
                      {item.description && (
                        <div className="text-xs text-muted-foreground">
                          {item.description}
                        </div>
                      )}
                    </div>
                  </Command.Item>
                );
              })}
            </Command.Group>

            {/* Actions Group */}
            <Command.Group heading="작업" className="[&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted-foreground [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5">
              {actionItems.map((item) => {
                const Icon = item.icon;
                return (
                  <Command.Item
                    key={item.id}
                    value={`${item.label} ${item.description} ${item.keywords?.join(' ')}`}
                    onSelect={item.onSelect}
                    className={cn(
                      'relative flex cursor-pointer select-none items-center rounded-md px-2 py-2.5 text-sm outline-none aria-selected:bg-accent aria-selected:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50 hover:bg-accent',
                      item.id === 'action-panic' && 'text-destructive'
                    )}
                  >
                    {Icon && <Icon className="mr-3 h-4 w-4" />}
                    <div className="flex-1">
                      <div className="font-medium">{item.label}</div>
                      {item.description && (
                        <div className="text-xs text-muted-foreground">
                          {item.description}
                        </div>
                      )}
                    </div>
                  </Command.Item>
                );
              })}
            </Command.Group>
          </Command.List>
          <div className="flex items-center justify-between border-t px-3 py-2 text-xs text-muted-foreground">
            <div className="flex items-center gap-4">
              <span className="flex items-center gap-1">
                <kbd className="pointer-events-none inline-flex h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium">
                  ↑↓
                </kbd>
                탐색
              </span>
              <span className="flex items-center gap-1">
                <kbd className="pointer-events-none inline-flex h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium">
                  ↵
                </kbd>
                선택
              </span>
            </div>
            <span className="flex items-center gap-1">
              <kbd className="pointer-events-none inline-flex h-5 select-none items-center gap-1 rounded border bg-muted px-1.5 font-mono text-[10px] font-medium">
                ⌘K
              </kbd>
              토글
            </span>
          </div>
        </Command>
      </DialogContent>
    </Dialog>
  );
}

/**
 * Hook to use Command Palette
 */
export function useCommandPalette() {
  const [open, setOpen] = useState(false);

  const toggle = useCallback(() => {
    setOpen((prev) => !prev);
  }, []);

  return {
    open,
    setOpen,
    toggle,
  };
}
