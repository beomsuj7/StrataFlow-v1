'use client';

import { useCorrelationMatrix, useStockNames } from '@/lib/hooks/use-queries';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeletons';
import { cn } from '@/lib/utils';
import { AlertCircle, RefreshCw } from 'lucide-react';

interface CorrelationMatrixPanelProps {
    readonly symbols: string[];
}

export function CorrelationMatrixPanel({ symbols }: CorrelationMatrixPanelProps) {
    const { data: correlation, isLoading, isError, refetch } = useCorrelationMatrix(symbols, {
        enabled: symbols.length >= 2,
    });
    const { data: nameMap } = useStockNames(symbols, {
        enabled: symbols.length >= 2,
    });

    const getLabel = (sym: string) => {
        const name = nameMap?.[sym];
        if (!name || name === sym) return sym;
        return name.length > 6 ? name.slice(0, 6) + '…' : name;
    };

    if (symbols.length < 2) {
        return (
            <div className="p-6 text-center text-sm text-muted-foreground">
                상관관계 분석을 위해 최소 2개 이상의 보유종목이 필요합니다
            </div>
        );
    }

    if (isLoading) {
        return (
            <div className="p-6 space-y-3">
                <Skeleton className="h-5 w-48" />
                <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${Math.min(symbols.length + 1, 6)}, 1fr)` }}>
                    {Array.from({ length: Math.min(symbols.length + 1, 6) * Math.min(symbols.length + 1, 6) }).map((_, i) => (
                        <Skeleton key={i} className="h-8 w-full rounded" />
                    ))}
                </div>
            </div>
        );
    }

    if (isError) {
        return (
            <div className="flex flex-col items-center justify-center p-12 gap-3">
                <AlertCircle className="h-10 w-10 text-destructive/60" />
                <p className="text-sm text-muted-foreground">상관관계 데이터를 불러올 수 없습니다</p>
                <Button variant="outline" size="sm" onClick={() => refetch()}>
                    <RefreshCw className="h-4 w-4 mr-2" />
                    다시 시도
                </Button>
            </div>
        );
    }

    const matrix = correlation?.matrix ?? [];
    const syms = correlation?.symbols ?? symbols;

    const getCellColor = (val: number) => {
        if (val >= 0.7) return 'bg-red-500/80 text-white';
        if (val >= 0.4) return 'bg-red-300/50 text-red-900 dark:text-red-100';
        if (val >= -0.4) return 'bg-gray-200/50 dark:bg-gray-700/50';
        if (val >= -0.7) return 'bg-blue-300/50 text-blue-900 dark:text-blue-100';
        return 'bg-blue-500/80 text-white';
    };

    return (
        <div className="p-4">
            <Card>
                <CardHeader className="py-3 px-3 sm:px-4">
                    <CardTitle className="text-sm">종목 상관관계 매트릭스</CardTitle>
                    <CardDescription className="text-xs">
                        빨강 = 양의 상관 (같이 움직임) / 파랑 = 음의 상관 (반대 움직임)
                    </CardDescription>
                </CardHeader>
                <CardContent className="px-4 pb-4 overflow-x-auto">
                    <table className="text-[10px] sm:text-xs border-collapse w-full">
                        <thead>
                            <tr>
                                <th className="p-1 sm:p-2 text-left font-medium" />
                                {syms.map((s) => (
                                    <th key={s} className="p-1 sm:p-2 text-center font-medium min-w-[45px] sm:min-w-[60px]" title={s}>{getLabel(s)}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {syms.map((rowSym, ri) => (
                                <tr key={rowSym}>
                                    <td className="p-1 font-medium whitespace-nowrap" title={rowSym}>{getLabel(rowSym)}</td>
                                    {syms.map((colSym, ci) => {
                                        const val = Number(matrix[ri]?.[ci] ?? 0);
                                        return (
                                            <td
                                                key={colSym}
                                                className={cn('p-1 text-center font-mono rounded', ri === ci ? 'bg-primary/20 font-bold' : getCellColor(val))}
                                                title={`${getLabel(rowSym)} ↔ ${getLabel(colSym)}: ${Number(val).toFixed(3)}`}
                                            >
                                                {Number(val).toFixed(2)}
                                            </td>
                                        );
                                    })}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                    {/* #10: Color scale legend */}
                    <div className="flex items-center gap-2 mt-3 text-[10px] text-muted-foreground">
                        <span>-1.0</span>
                        <div className="flex-1 h-3 rounded-full overflow-hidden flex">
                            <div className="flex-1 bg-blue-500/80" />
                            <div className="flex-1 bg-blue-300/50" />
                            <div className="flex-1 bg-gray-200/50 dark:bg-gray-700/50" />
                            <div className="flex-1 bg-red-300/50" />
                            <div className="flex-1 bg-red-500/80" />
                        </div>
                        <span>+1.0</span>
                    </div>
                </CardContent>
            </Card>
        </div>
    );
}
