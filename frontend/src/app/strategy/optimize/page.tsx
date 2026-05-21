/**
 * Strategy Optimization Page
 * 
 * Advanced parameter optimization with:
 * - Multi-parameter range configuration
 * - 2D heatmap visualization
 * - Top results ranking
 * - One-click parameter application
 */
'use client';

import { useState, useMemo, useEffect, useRef } from 'react';
import { useStrategies, useOptimizeStrategy } from '@/lib/hooks/use-queries';
import type { OptimizeRequest } from '@/types/api-types';
import { useOptimizationStore } from '@/stores/optimization-store';
import { OptimizationHeatmap, OptimizationResult } from '@/components/strategy/OptimizationHeatmap';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Settings, Play, TrendingUp, AlertTriangle, Loader2, Star, CheckCircle2 } from 'lucide-react';
import { toast } from 'react-hot-toast';
import { cn } from '@/lib/utils';
import { ErrorBoundary } from '@/components/errors/ErrorBoundary';
import { strategyApi } from '@/lib/api';

interface ParameterConfig {
  name: string;
  min: number;
  max: number;
  step: number;
}

export default function OptimizationPage() {
  return (
    <ErrorBoundary name="OptimizationPage">
      <OptimizationContent />
    </ErrorBoundary>
  )
}

function OptimizationContent() {
  // State
  const [selectedStrategyId, setSelectedStrategyId] = useState<string>('');
  const [parameters, setParameters] = useState<ParameterConfig[]>([
    { name: 'ma_short', min: 5, max: 50, step: 5 },
    { name: 'ma_long', min: 50, max: 200, step: 10 },
  ]);
  const [optimizationMetric, setOptimizationMetric] = useState<'sharpe_ratio' | 'total_return' | 'win_rate'>('sharpe_ratio');
  const [selectedParams, setSelectedParams] = useState<[string, string]>(['ma_short', 'ma_long']);
  const [showApplyDialog, setShowApplyDialog] = useState(false);
  const [resultToApply, setResultToApply] = useState<OptimizationResult | null>(null);

  // Store
  const {
    currentTask,
    isRunning,
    progress,
    results,
    setResults,
    selectResult,
    startOptimization,
    updateProgress,
    completeOptimization,
    failOptimization,
    resetOptimization,
  } = useOptimizationStore();

  // Metric display labels (Korean)
  const METRIC_LABELS: Record<string, string> = {
    sharpe_ratio: '샤프 비율',
    total_return: '총 수익률',
    win_rate: '승률',
    max_drawdown: '최대 낙폭',
    profit_factor: '수익 팩터',
    sortino_ratio: '소르티노 비율',
  };

  // Fetch strategies
  const { data: strategies = [], isLoading: strategiesLoading, isError: strategiesError } = useStrategies();

  // Optimization mutation
  const optimizeMutation = useOptimizeStrategy({
    onSuccess: (data) => {
      if (data.status === 'completed' && data.results) {
        setResults(data.results);
        completeOptimization();
        toast.success(`최적화 완료! ${data.results.length}개 조합 발견.`);
      } else if (data.status === 'running' || data.status === 'pending') {
        // Start polling for status
        startPolling(data.task_id);
        toast.success('최적화 시작됨. 몇 분 소요될 수 있습니다...');
      }
    },
    onError: (error: Error) => {
      failOptimization(error.message);
      toast.error(`최적화 실패: ${error.message}`);
    },
  });

  // Status polling
  const [pollingTaskId, setPollingTaskId] = useState<string | null>(null);
  const pollErrorCountRef = useRef(0);
  const MAX_POLL_RETRIES = 60; // 5 minutes max (60 × 5s)
  
  useEffect(() => {
    if (!pollingTaskId) return;
    pollErrorCountRef.current = 0;

    const interval = setInterval(async () => {
      try {
        const status = await strategyApi.getOptimizationStatus(pollingTaskId);
        pollErrorCountRef.current = 0; // reset on success
        
        if (status.status === 'completed' && status.results) {
          setResults(status.results);
          completeOptimization();
          setPollingTaskId(null);
          toast.success('최적화 완료!');
        } else if (status.status === 'failed') {
          failOptimization(status.error || '알 수 없는 오류');
          setPollingTaskId(null);
          toast.error('최적화 실패');
        } else if (status.status === 'running' || status.status === 'pending') {
          // Update progress bar with server-reported progress
          updateProgress(
            status.progress ?? 0,
            status.completed_combinations ?? 0
          );
        }
      } catch (error) {
        pollErrorCountRef.current++;
        if (pollErrorCountRef.current >= MAX_POLL_RETRIES) {
          failOptimization('폴링 시간 초과 -- 서버 연결을 확인하세요');
          setPollingTaskId(null);
          toast.error('최적화 폴링 시간 초과');
        }
      }
    }, 5000);

    return () => clearInterval(interval);
  }, [pollingTaskId, setResults, updateProgress, completeOptimization, failOptimization]);

  const startPolling = (taskId: string) => {
    setPollingTaskId(taskId);
  };

  // Calculate total combinations
  const totalCombinations = useMemo(() => {
    return parameters.reduce((total, param) => {
      const steps = Math.floor((param.max - param.min) / param.step) + 1;
      return total * steps;
    }, 1);
  }, [parameters]);

  // Estimated time (rough heuristic: 500ms per combination)
  const estimatedTimeSeconds = useMemo(() => {
    return Math.ceil(totalCombinations * 0.5);
  }, [totalCombinations]);

  // Handle optimization start
  const handleStartOptimization = () => {
    if (!selectedStrategyId) {
      toast.error('먼저 전략을 선택해주세요');
      return;
    }

    // Validate parameter configurations
    for (const param of parameters) {
      if (!param.name.trim()) {
        toast.error('파라미터 이름을 입력해주세요');
        return;
      }
      if (!Number.isFinite(param.min) || !Number.isFinite(param.max) || !Number.isFinite(param.step)) {
        toast.error(`"${param.name}": 최소/최대/스텝 값이 유효한 숫자여야 합니다`);
        return;
      }
      if (param.step <= 0) {
        toast.error(`"${param.name}": 스텝은 0보다 커야 합니다`);
        return;
      }
      if (param.min >= param.max) {
        toast.error(`"${param.name}": 최소값은 최대값보다 작아야 합니다`);
        return;
      }
    }

    if (totalCombinations > 2500) {
      toast.error('조합이 너무 많습니다. 스텝 크기를 늘려주세요 (최대 2,500개 조합).');
      return;
    }

    const paramRanges: Record<string, { min: number; max: number; step: number }> = {};
    parameters.forEach((param) => {
      paramRanges[param.name] = {
        min: param.min,
        max: param.max,
        step: param.step,
      };
    });

    const task = {
      id: `opt_${Date.now()}`,
      strategy_id: parseInt(selectedStrategyId),
      status: 'pending' as const,
      progress: 0,
      total_combinations: totalCombinations,
      completed_combinations: 0,
      started_at: new Date().toISOString(),
    };

    startOptimization(task);

    optimizeMutation.mutate({
      strategy_id: parseInt(selectedStrategyId),
      parameters: paramRanges,
      metric: optimizationMetric,
    });
  };

  // Handle apply result
  const handleApplyResult = (result: OptimizationResult) => {
    setResultToApply(result);
    setShowApplyDialog(true);
  };

  const confirmApplyResult = async () => {
    if (!resultToApply || !selectedStrategyId) return;

    try {
      await strategyApi.updateStrategy(selectedStrategyId, {
        parameters: resultToApply.parameters,
      });
      toast.success('전략 파라미터가 업데이트되었습니다!');
      setShowApplyDialog(false);
    } catch (error: unknown) {
      toast.error(`파라미터 적용 실패: ${error instanceof Error ? error.message : '알 수 없는 오류'}`);
    }
  };

  // Parameter management
  const handleAddParameter = () => {
    setParameters([...parameters, { name: `param_${parameters.length + 1}`, min: 0, max: 100, step: 10 }]);
  };

  const handleRemoveParameter = (index: number) => {
    setParameters(parameters.filter((_, i) => i !== index));
  };

  const handleUpdateParameter = (index: number, field: keyof ParameterConfig, value: string | number) => {
    const updated = [...parameters];
    updated[index] = { ...updated[index], [field]: value };
    setParameters(updated);
  };

  // Top results (sorted by metric)
  const topResults = useMemo(() => {
    return [...results]
      .sort((a, b) => b.metrics[optimizationMetric] - a.metrics[optimizationMetric])
      .slice(0, 10);
  }, [results, optimizationMetric]);

  return (
    <div className="space-y-4 sm:space-y-6 animate-in fade-in duration-500" data-testid="optimize-page">
      {/* Header */}
      <div>
        <h2 className="text-xl sm:text-2xl md:text-3xl font-bold tracking-tight">전략 최적화</h2>
        <p className="text-xs sm:text-sm text-muted-foreground">
          과학적 그리드 검색으로 최적 파라미터를 찾으세요
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left column: Setup Form */}
        <div className="lg:col-span-1 space-y-6">
          {/* Strategy Selection */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Settings className="w-5 h-5" />
                구성
              </CardTitle>
              <CardDescription>전략 및 파라미터 선택</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <Label>전략</Label>
                {strategiesLoading ? (
                  <div className="h-10 bg-muted animate-pulse rounded-md mt-1" />
                ) : strategiesError ? (
                  <div className="h-10 flex items-center rounded-md border border-destructive/30 px-3 mt-1">
                    <p className="text-sm text-destructive">전략 목록 로드 실패</p>
                  </div>
                ) : (
                <Select value={selectedStrategyId} onValueChange={setSelectedStrategyId}>
                  <SelectTrigger>
                    <SelectValue placeholder="전략 선택" />
                  </SelectTrigger>
                  <SelectContent>
                    {strategies.map((strategy) => (
                      <SelectItem key={strategy.id} value={strategy.id.toString()}>
                        {strategy.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                )}
              </div>

              <div>
                <Label>최적화 지표</Label>
                <Select value={optimizationMetric} onValueChange={(v: string) => setOptimizationMetric(v as typeof optimizationMetric)}>
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="sharpe_ratio">샤프 비율</SelectItem>
                    <SelectItem value="total_return">총 수익률</SelectItem>
                    <SelectItem value="win_rate">승률</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </CardContent>
          </Card>

          {/* Parameter Ranges */}
          <Card>
            <CardHeader>
              <CardTitle>파라미터 범위</CardTitle>
              <CardDescription>각 파라미터의 최소, 최대, 단계 정의</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {parameters.map((param, index) => (
                <div key={index} className="space-y-2 p-3 border rounded-lg">
                  <div className="flex items-center justify-between">
                    <Input
                      value={param.name}
                      onChange={(e) => handleUpdateParameter(index, 'name', e.target.value)}
                      placeholder="파라미터명"
                      className="font-mono text-sm"
                    />
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => handleRemoveParameter(index)}
                      disabled={parameters.length <= 2}
                    >
                      삭제
                    </Button>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <div>
                      <Label className="text-xs">최소</Label>
                      <Input
                        type="number"
                        value={param.min}
                        onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) handleUpdateParameter(index, 'min', v) }}
                      />
                    </div>
                    <div>
                      <Label className="text-xs">최대</Label>
                      <Input
                        type="number"
                        value={param.max}
                        onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) handleUpdateParameter(index, 'max', v) }}
                      />
                    </div>
                    <div>
                      <Label className="text-xs">단계</Label>
                      <Input
                        type="number"
                        value={param.step}
                        onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) handleUpdateParameter(index, 'step', v) }}
                      />
                    </div>
                  </div>
                </div>
              ))}
              <Button variant="outline" size="sm" onClick={handleAddParameter} className="w-full">
                + 파라미터 추가
              </Button>
            </CardContent>
          </Card>

          {/* Estimated Run Info */}
          <Card>
            <CardContent className="pt-6">
              <div className="space-y-3">
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">총 조합 수:</span>
                  <span className={cn(
                    "font-bold",
                    totalCombinations > 2500 ? 'text-red-600 dark:text-red-400' : 'text-green-600 dark:text-green-400'
                  )}>
                    {totalCombinations.toLocaleString()}
                  </span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">예상 시간:</span>
                  <span className="font-medium">
                    ~{Math.floor(estimatedTimeSeconds / 60)}m {estimatedTimeSeconds % 60}s
                  </span>
                </div>
                {totalCombinations > 2500 && (
                  <div className="flex items-start gap-2 text-xs text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-950/20 p-2 rounded">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>조합이 너무 많습니다. 단계 크기를 늘려주세요.</span>
                  </div>
                )}
              </div>

              <Button
                onClick={handleStartOptimization}
                disabled={isRunning || !selectedStrategyId || totalCombinations > 2500}
                className="w-full mt-4"
              >
                {isRunning ? (
                  <>
                    <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                    실행 중... {progress}%
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4 mr-2" />
                    최적화 시작
                  </>
                )}
              </Button>

              {isRunning && (
                <div className="mt-4 space-y-2">
                  <Progress value={progress} className="h-2" />
                  <p className="text-xs text-center text-muted-foreground">
                    {currentTask?.completed_combinations ?? 0} / {currentTask?.total_combinations ?? 0} 조합 테스트됨
                  </p>
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right column: Results */}
        <div className="lg:col-span-2 space-y-6">
          {results.length > 0 && (
            <>
              {/* Heatmap */}
              <OptimizationHeatmap
                results={results}
                paramX={selectedParams[0]}
                paramY={selectedParams[1]}
                metric={optimizationMetric}
                onResultClick={(result: OptimizationResult) => selectResult(result)}
                onApplyBest={handleApplyResult}
              />

              {/* Top Results Table */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <TrendingUp className="w-5 h-5" />
                    상위 10 결과
                  </CardTitle>
                  <CardDescription>
                    {METRIC_LABELS[optimizationMetric] ?? optimizationMetric.replace('_', ' ')}으로 정렬된 최적 파라미터 조합
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-12">#</TableHead>
                        {parameters.map((param) => (
                          <TableHead key={param.name}>{param.name}</TableHead>
                        ))}
                        <TableHead>샤프</TableHead>
                        <TableHead>수익률</TableHead>
                        <TableHead>승률</TableHead>
                        <TableHead>작업</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {topResults.map((result, index) => (
                        <TableRow key={index} className={cn(
                          index === 0 && 'bg-green-50 dark:bg-green-950/20'
                        )}>
                          <TableCell>
                            {index === 0 && <Star className="w-4 h-4 text-yellow-500" />}
                            {index > 0 && index + 1}
                          </TableCell>
                          {parameters.map((param) => (
                            <TableCell key={param.name} className="font-mono text-sm">
                              {result.parameters[param.name]}
                            </TableCell>
                          ))}
                          <TableCell>
                            <Badge variant={result.metrics.sharpe_ratio > 1.5 ? 'default' : 'secondary'}>
                              {Number(result.metrics.sharpe_ratio).toFixed(2)}
                            </Badge>
                          </TableCell>
                          <TableCell className={cn(
                            result.metrics.total_return >= 0 ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
                          )}>
                            {result.metrics.total_return >= 0 ? '+' : ''}
                            {Number(result.metrics.total_return).toFixed(2)}%
                          </TableCell>
                          <TableCell>{Number(result.metrics.win_rate).toFixed(1)}%</TableCell>
                          <TableCell>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => handleApplyResult(result)}
                            >
                              <CheckCircle2 className="w-3 h-3 mr-1" />
                              적용
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
            </>
          )}

          {results.length === 0 && !isRunning && (
            <Card>
              <CardContent className="py-12">
                <div className="text-center text-muted-foreground">
                  <Settings className="w-12 h-12 mx-auto mb-4 opacity-50" />
                  <p>파라미터를 설정하고 &ldquo;최적화 시작&rdquo;을 클릭하여 시작하세요</p>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Apply Confirmation Dialog */}
      <AlertDialog open={showApplyDialog} onOpenChange={setShowApplyDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>최적화된 파라미터를 적용하시겠습니까?</AlertDialogTitle>
            <AlertDialogDescription>
              다음 파라미터로 전략 구성이 업데이트됩니다:
              {resultToApply && (
                <div className="mt-4 p-3 bg-gray-100 dark:bg-gray-800 rounded font-mono text-sm">
                  {Object.entries(resultToApply.parameters).map(([key, value]) => (
                    <div key={key} className="flex justify-between">
                      <span>{key}:</span>
                      <span className="font-bold">{value}</span>
                    </div>
                  ))}
                </div>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>취소</AlertDialogCancel>
            <AlertDialogAction onClick={confirmApplyResult}>
              확인 & 적용
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
