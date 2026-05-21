/**
 * Strategy Creation Wizard
 *
 * 3-step guided flow:
 *   Step 1: Select strategy type (8 types with descriptions)
 *   Step 2: Configure name, symbols, parameters, risk limits
 *   Step 3: Review & Deploy
 *
 * Uses strategyApi.createStrategy() -> POST /api/v1/strategies
 *
 * Route: /strategy/new
 */
'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useCreateStrategy } from '@/lib/hooks/use-queries';
import { useStrategySchemas } from '@/lib/hooks/use-strategy-queries';

import { ErrorBoundary } from '@/components/errors/ErrorBoundary';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import {
  TrendingUp,
  ArrowLeft,
  ArrowRight,
  Check,
  Loader2,
  Zap,
  BarChart3,
  GitBranch,
  Brain,
  Repeat,
  Newspaper,
  Code2,
  Shuffle,
  Shield,
  Plus,
  X,
  Rocket,
  AlertCircle,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { toast } from 'react-hot-toast';


// ============================================
// Strategy Type Definitions
// ============================================
const STRATEGY_TYPES = [
  {
    type: 'META_STRATEGY',
    label: '마켓 레짐 메타전략 ⭐ 추천',
    icon: Shield,
    color: 'emerald',
    description: '시장 국면 자동 판별 → 최적 전략 자동 전환',
    details: '상승/횡보/하락 국면을 MA·ADX·ATR·RSI 복합 스코어로 판별하고, 국면별 서브전략(돌파·MA교차·RSI+BB·VWAP 등)을 동적으로 활성화·배분합니다. 블렌딩 전환으로 급격한 포지션 변동을 방지합니다.',
    defaultParams: {},
  },
  {
    type: 'MOMENTUM',
    label: '모멘텀',
    icon: TrendingUp,
    color: 'blue',
    description: '가격 추세와 모멘텀 신호를 추종',
    details: '강한 상승 모멘텀(MA 교차, RSI 돌파)이 나타날 때 매수합니다. 추세 시장에 적합합니다.',
    defaultParams: { ma_short: 20, ma_long: 50, rsi_threshold: 70 },
  },
  {
    type: 'MEAN_REVERSION',
    label: '평균 회귀',
    icon: Repeat,
    color: 'green',
    description: '역사적 평균으로부터의 가격 편차를 거래',
    details: '과도하게 확장된 가격이 평균으로 돌아올 것이라는 베팅입니다. 볼린저 밴드와 z-점수 신호를 사용합니다.',
    defaultParams: { lookback: 20, z_entry: 2.0, z_exit: 0.5 },
  },
  {
    type: 'BREAKOUT',
    label: '돌파',
    icon: Zap,
    color: 'orange',
    description: '보합 영역에서의 가격 돌파를 포착',
    details: '거래량 확인과 함께 저항선 돌파 또는 지지선 붕괴 시 진입합니다.',
    defaultParams: { lookback: 20, volume_multiplier: 1.5, atr_multiplier: 2.0 },
  },
  {
    type: 'PAIRS_TRADING',
    label: '페어 트레이딩',
    icon: GitBranch,
    color: 'purple',
    description: '상관관계 종목 간 통계적 차익거래',
    details: '공적분된 종목 쌍을 식별하고 스프레드가 균형에서 벗어날 때 거래합니다.',
    defaultParams: { lookback: 60, entry_z: 2.0, exit_z: 0.5, hedge_ratio: 1.0 },
  },
  {
    type: 'ARBITRAGE',
    label: '차익거래',
    icon: Shuffle,
    color: 'cyan',
    description: '거래소 간 가격 비효율성 활용',
    details: '무위험(또는 저위험) 스프레드를 포착하기 위해 관련 상품을 동시에 매수/매도합니다.',
    defaultParams: { min_spread_pct: 0.5, max_hold_seconds: 60 },
  },
  {
    type: 'NEWS_BASED',
    label: '뉴스 기반',
    icon: Newspaper,
    color: 'yellow',
    description: '뉴스 감성 및 이벤트 신호로 거래',
    details: '한국 시장 뉴스에 대한 AI 감성 분석(KR-FinBert-SC)을 사용하여 매수/매도 신호를 생성합니다.',
    defaultParams: { sentiment_threshold: 0.7, hold_days: 3, max_positions: 5 },
  },
  {
    type: 'AI_DRIVEN',
    label: 'AI 기반',
    icon: Brain,
    color: 'pink',
    description: '머신러닝 + RAG 기반 의사결정',
    details: '차트 패턴 인식 및 RAG 기반 리서치를 포함한 시장 분석을 위해 GPT-4/Claude를 활용합니다.',
    defaultParams: { confidence_threshold: 0.8, model: 'gpt-4', max_positions: 3 },
  },
  {
    type: 'CUSTOM',
    label: '커스텀',
    icon: Code2,
    color: 'gray',
    description: '사용자 정의 파라미터로 로직 구성',
    details: '임의의 파라미터 키와 값을 정의할 수 있습니다. 완전한 제어를 원하는 고급 사용자용.',
    defaultParams: {},
  },
] as const;

type StrategyType = (typeof STRATEGY_TYPES)[number]['type'];

const COLOR_MAP: Record<string, string> = {
  emerald: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/30',
  blue: 'bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/30',
  green: 'bg-green-500/10 text-green-600 dark:text-green-400 border-green-500/30',
  orange: 'bg-orange-500/10 text-orange-600 dark:text-orange-400 border-orange-500/30',
  purple: 'bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-500/30',
  cyan: 'bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border-cyan-500/30',
  yellow: 'bg-yellow-500/10 text-yellow-600 dark:text-yellow-400 border-yellow-500/30',
  pink: 'bg-pink-500/10 text-pink-600 dark:text-pink-400 border-pink-500/30',
  gray: 'bg-gray-500/10 text-gray-600 dark:text-gray-400 border-gray-500/30',
};

const RING_MAP: Record<string, string> = {
  emerald: 'ring-emerald-500/50',
  blue: 'ring-blue-500/50',
  green: 'ring-green-500/50',
  orange: 'ring-orange-500/50',
  purple: 'ring-purple-500/50',
  cyan: 'ring-cyan-500/50',
  yellow: 'ring-yellow-500/50',
  pink: 'ring-pink-500/50',
  gray: 'ring-gray-500/50',
};

// Map wizard strategy types → backend schema types
const TYPE_TO_SCHEMA_MAP: Record<string, string[]> = {
  META_STRATEGY: ['meta_strategy'],
  MOMENTUM: ['bs_custom', 'ma_cross'],
  MEAN_REVERSION: ['rsi_bollinger', 'vwap'],
  BREAKOUT: ['bs_custom'],
  PAIRS_TRADING: [],
  ARBITRAGE: [],
  NEWS_BASED: [],
  AI_DRIVEN: [],
  CUSTOM: ['meta_strategy', 'bs_custom', 'ma_cross', 'rsi_bollinger', 'vwap', 'atr_trailing', 'twap'],
};

// ============================================
// Wizard Page
// ============================================
export default function StrategyWizardPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);

  // Step 1 state
  const [selectedType, setSelectedType] = useState<StrategyType | ''>('');

  // Step 2 state
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [parameters, setParameters] = useState<Record<string, string | number | boolean>>({});
  const [riskLimits, setRiskLimits] = useState({
    maxPositionSize: 10000000,
    maxDailyLoss: 500000,
    maxTotalExposure: 50000000,
    stopLossPct: 3,
    takeProfitPct: 5,
  });

  // Create mutation
  const createMutation = useCreateStrategy({
    onSuccess: (data) => {
      toast.success(`"${name}" 전략이 생성되었습니다!`);
      router.push('/strategy');
    },
    onError: (error: Error) => {
      toast.error(`전략 생성 실패: ${error.message}`);
    },
  });

  // Strategy parameter schemas from backend
  const { data: strategySchemas } = useStrategySchemas();

  const typeDef = STRATEGY_TYPES.find((t) => t.type === selectedType);

  // When type changes, load default params
  const handleTypeSelect = (type: StrategyType) => {
    setSelectedType(type);
    const def = STRATEGY_TYPES.find((t) => t.type === type);
    if (def) {
      setParameters({ ...def.defaultParams });
      setName(`나의 ${def.label} 전략`);
    }
  };

  // Step validation
  const canProceedStep1 = !!selectedType;
  // Name must contain at least one alphanumeric or Korean character
  const nameHasContent = /[a-zA-Z0-9\uAC00-\uD7A3]/.test(name.trim());
  const riskValid =
    riskLimits.stopLossPct > 0 &&
    riskLimits.takeProfitPct > 0 &&
    riskLimits.maxDailyLoss > 0 &&
    riskLimits.maxPositionSize > 0 &&
    riskLimits.maxTotalExposure > 0;
  const canProceedStep2 = name.trim().length >= 2 && nameHasContent && riskValid;
  const canSubmit = canProceedStep1 && canProceedStep2 && riskValid;

  const steps = [
    { num: 1, label: '유형' },
    { num: 2, label: '구성' },
    { num: 3, label: '배포' },
  ];

  return (
    <ErrorBoundary>
    <div className="max-w-4xl space-y-4 sm:space-y-6">
      {/* Header */}
      <div className="flex items-center gap-3 sm:gap-4">
        <Button variant="ghost" size="icon" onClick={() => router.push('/strategy')}>
          <ArrowLeft className="h-5 w-5" />
        </Button>
        <div>
          <h1 className="text-xl sm:text-2xl md:text-3xl font-bold tracking-tight">전략 생성</h1>
          <p className="text-xs sm:text-sm text-muted-foreground mt-0.5 sm:mt-1">
            새로운 거래 전략을 구성하고 배포하는 가이드 마법사
          </p>
        </div>
      </div>

      {/* Step Indicator */}
      <div className="flex items-center justify-center gap-2">
        {steps.map(({ num, label }, i) => (
          <div key={num} className="flex items-center gap-2">
            <button
              onClick={() => {
                if (num < step) setStep(num);
              }}
              className={cn(
                'flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium transition-all',
                step === num
                  ? 'bg-primary text-primary-foreground shadow-sm'
                  : step > num
                    ? 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 cursor-pointer hover:ring-2 hover:ring-green-500/30'
                    : 'bg-muted text-muted-foreground'
              )}
            >
              {step > num ? <Check className="h-4 w-4" /> : <span>{num}</span>}
              {label}
            </button>
            {i < steps.length - 1 && (
              <div className={cn('w-8 h-0.5', step > num ? 'bg-green-500' : 'bg-muted')} />
            )}
          </div>
        ))}
      </div>

      {/* ============================================ */}
      {/* STEP 1: TYPE SELECTION                       */}
      {/* ============================================ */}
      {step === 1 && (
        <div className="space-y-4">
          <h2 className="text-lg font-semibold">전략 유형 선택</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {STRATEGY_TYPES.map((st) => {
              const Icon = st.icon;
              const isSelected = selectedType === st.type;
              return (
                <Card
                  key={st.type}
                  data-testid={`strategy-type-${st.type}`}
                  className={cn(
                    'cursor-pointer transition-all hover:shadow-md',
                    isSelected ? `ring-2 ${RING_MAP[st.color]} shadow-md` : 'hover:ring-1 hover:ring-border'
                  )}
                  onClick={() => handleTypeSelect(st.type)}
                >
                  <CardContent className="p-4 flex items-start gap-3">
                    <div className={cn('w-10 h-10 rounded-lg flex items-center justify-center shrink-0 border', COLOR_MAP[st.color])}>
                      <Icon className="h-5 w-5" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <p className="font-semibold text-sm">{st.label}</p>
                        {isSelected && (
                          <Badge variant="default" className="text-xs h-5">선택됨</Badge>
                        )}
                      </div>
                      <p className="text-xs text-muted-foreground mt-0.5">{st.description}</p>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {/* Type detail */}
          {typeDef && (
            <Card className="bg-muted/30 border-dashed">
              <CardContent className="p-4">
                <p className="text-sm">{typeDef.details}</p>
                <div className="flex flex-wrap gap-2 mt-3">
                  {Object.entries(typeDef.defaultParams).map(([k, v]) => (
                    <Badge key={k} variant="secondary" className="text-xs">
                      {k}: {String(v)}
                    </Badge>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}

          <div className="flex justify-end">
            <Button disabled={!canProceedStep1} onClick={() => setStep(2)}>
              다음 <ArrowRight className="h-4 w-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ============================================ */}
      {/* STEP 2: CONFIGURATION                        */}
      {/* ============================================ */}
      {step === 2 && (
        <div className="space-y-6">
          <h2 className="text-lg font-semibold">전략 구성</h2>

          {/* Basic Info */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">기본 정보</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <Label>전략 이름 *</Label>
                  <Input data-testid="strategy-name-input" value={name} onChange={(e) => setName(e.target.value)} placeholder="나의 모멘텀 전략" maxLength={100} />
                  {name.trim().length > 0 && name.trim().length < 2 && (
                    <p data-testid="strategy-name-hint" className="text-xs text-destructive mt-1">최소 2자 이상 입력해주세요</p>
                  )}
                  {name.trim().length >= 2 && !nameHasContent && (
                    <p data-testid="strategy-name-hint" className="text-xs text-destructive mt-1">문자 또는 숫자가 포함되어야 합니다</p>
                  )}
                </div>
                <div>
                  <Label>유형</Label>
                  <div className="flex items-center gap-2 mt-2 text-sm">
                    {typeDef && (
                      <>
                        <Badge variant="outline" className={cn('border', COLOR_MAP[typeDef.color])}>
                          {typeDef.label}
                        </Badge>
                        <button onClick={() => setStep(1)} className="text-xs text-primary hover:underline">변경</button>
                      </>
                    )}
                  </div>
                </div>
              </div>
              <div>
                <Label>설명 (선택사항)</Label>
                <textarea
                  data-testid="strategy-description-input"
                  value={description}
                  onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => setDescription(e.target.value)}
                  placeholder="전략 접근 방식을 설명하세요..."
                  rows={2}
                  className="flex min-h-[60px] w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                />
              </div>
            </CardContent>
          </Card>

          {/* 종목 자동 선정 안내 — 모든 전략 공통 */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base flex items-center gap-2">
                <Rocket className="h-4 w-4 text-emerald-500" />
                종목 자동 선정
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">
                종목은 시스템이 자동으로 선정합니다. StockScreener가 매일 08:30에 수급·추세·거래량·이격도 5개 조건으로 스크리닝하고,
                AI 추천 엔진(FinBERT + LLM)이 최종 30종목을 확정합니다. TradingEngine이 실시간 모니터링을 자동으로 시작합니다.
              </p>
            </CardContent>
          </Card>

          {/* Strategy Parameters -- driven by backend schemas */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">전략 파라미터</CardTitle>
              <CardDescription>알고리즘 임계값 설정 (백엔드 스키마 기반)</CardDescription>
            </CardHeader>
            <CardContent>
              {(() => {
                const schemaTypes = TYPE_TO_SCHEMA_MAP[selectedType as string] || []
                const availableSchemas = (strategySchemas || []).filter(s => schemaTypes.includes(s.type))
                if (availableSchemas.length === 0) {
                  // Fallback: plain key-value params (legacy behavior)
                  if (Object.keys(parameters).length === 0) {
                    return <p className="text-sm text-muted-foreground py-4 text-center">이 전략 유형에 대한 파라미터가 없습니다</p>
                  }
                  return (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                      {Object.entries(parameters).map(([key, value]) => (
                        <div key={key}>
                          <Label className="text-xs">{key.replace(/_/g, ' ')}</Label>
                          {typeof value === 'boolean' ? (
                            <label className="flex items-center gap-2 mt-1 cursor-pointer">
                              <input
                                type="checkbox"
                                checked={value}
                                onChange={(e) => setParameters({ ...parameters, [key]: e.target.checked })}
                                className="h-4 w-4 rounded"
                              />
                              <span className="text-xs text-muted-foreground">{value ? '활성화' : '비활성화'}</span>
                            </label>
                          ) : typeof value === 'string' ? (
                            <Input
                              data-testid={`strategy-param-${key}`}
                              type="text"
                              value={value}
                              onChange={(e) => setParameters({ ...parameters, [key]: e.target.value })}
                            />
                          ) : (
                            <Input
                              data-testid={`strategy-param-${key}`}
                              type="number"
                              step="any"
                              value={value}
                              onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) setParameters({ ...parameters, [key]: v }) }}
                            />
                          )}
                        </div>
                      ))}
                    </div>
                  )
                }

                // Sub-strategy selector when multiple schemas available
                const activeSchemaType = (parameters._schemaType as string) || availableSchemas[0]?.type || ''
                const activeSchema = availableSchemas.find(s => s.type === activeSchemaType) || availableSchemas[0]

                // Group parameters
                const grouped: Record<string, typeof activeSchema.parameters> = {}
                if (activeSchema) {
                  for (const p of activeSchema.parameters) {
                    const g = p.group || '기타'
                    if (!grouped[g]) grouped[g] = []
                    grouped[g].push(p)
                  }
                }

                return (
                  <div className="space-y-4">
                    {availableSchemas.length > 1 && (
                      <div className="flex gap-2 flex-wrap">
                        {availableSchemas.map(s => (
                          <Button
                            key={s.type}
                            variant={activeSchemaType === s.type ? 'default' : 'outline'}
                            size="sm"
                            className="text-xs"
                            onClick={() => {
                              // Load defaults from selected schema
                              const newParams: Record<string, any> = { _schemaType: s.type }
                              for (const p of s.parameters) {
                                newParams[p.name] = parameters[p.name] ?? p.default
                              }
                              setParameters(newParams)
                            }}
                          >
                            {s.label}
                          </Button>
                        ))}
                      </div>
                    )}
                    {activeSchema && (
                      <p className="text-xs text-muted-foreground">{activeSchema.description}</p>
                    )}
                    {Object.entries(grouped).map(([groupName, params]) => (
                      <div key={groupName} className="border rounded-lg overflow-hidden">
                        <div className="px-3 py-2 bg-muted/50 text-xs font-semibold flex justify-between">
                          <span>{groupName}</span>
                          <span className="text-muted-foreground">{params.length}개</span>
                        </div>
                        <div className="p-3 grid grid-cols-1 sm:grid-cols-2 gap-3">
                          {params.map(param => (
                            <div key={param.name} className="space-y-1">
                              <Label className="text-xs flex justify-between">
                                <span>{param.label}</span>
                                {param.min != null && param.max != null && (
                                  <span className="text-[10px] text-muted-foreground">{param.min}~{param.max}</span>
                                )}
                              </Label>
                              {param.type === 'number' && (
                                <Input
                                  data-testid={`strategy-param-${param.name}`}
                                  type="number"
                                  value={parameters[param.name] as number ?? param.default}
                                  min={param.min}
                                  max={param.max}
                                  step={param.step}
                                  onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) setParameters({ ...parameters, [param.name]: v }) }}
                                  className="font-mono text-sm h-8"
                                />
                              )}
                              {param.type === 'select' && param.options && (
                                <select
                                  data-testid={`strategy-param-${param.name}`}
                                  value={(parameters[param.name] as string) ?? param.default}
                                  onChange={(e) => setParameters({ ...parameters, [param.name]: e.target.value })}
                                  className="w-full px-2 py-1.5 rounded-md border border-input bg-background text-foreground text-sm h-8"
                                >
                                  {param.options.map(opt => (
                                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                                  ))}
                                </select>
                              )}
                              {param.type === 'boolean' && (
                                <label className="flex items-center gap-2 cursor-pointer">
                                  <input
                                    data-testid={`strategy-param-${param.name}`}
                                    type="checkbox"
                                    checked={!!(parameters[param.name] ?? param.default)}
                                    onChange={(e) => setParameters({ ...parameters, [param.name]: e.target.checked })}
                                    className="h-4 w-4 rounded"
                                  />
                                  <span className="text-xs text-muted-foreground">{param.description}</span>
                                </label>
                              )}
                              {param.type === 'text' && (
                                <Input
                                  data-testid={`strategy-param-${param.name}`}
                                  type="text"
                                  value={(parameters[param.name] as string) ?? param.default}
                                  onChange={(e) => setParameters({ ...parameters, [param.name]: e.target.value })}
                                  className="text-sm h-8"
                                />
                              )}
                              {param.description && param.type !== 'boolean' && (
                                <p className="text-[10px] text-muted-foreground">{param.description}</p>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )
              })()}
            </CardContent>
          </Card>

          {/* Risk Limits */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex items-center gap-2">
                <Shield className="h-5 w-5 text-orange-500" />
                <CardTitle className="text-base">리스크 한도</CardTitle>
              </div>
              <CardDescription>자본 보호를 위한 가드레일 설정</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                <div>
                  <Label className="text-xs">최대 포지션 (W)</Label>
                  <Input
                    data-testid="strategy-risk-maxPositionSize"
                    aria-invalid={riskLimits.maxPositionSize <= 0}
                    type="number"
                    min="0"
                    value={riskLimits.maxPositionSize}
                    onChange={(e) => { const v = parseInt(e.target.value); if (!isNaN(v)) setRiskLimits({ ...riskLimits, maxPositionSize: Math.abs(v) }) }}
                  />
                  {riskLimits.maxPositionSize <= 0 && (
                    <p data-testid="strategy-risk-maxPositionSize-hint" className="text-xs text-amber-600 dark:text-amber-400 mt-1 flex items-center gap-1"><AlertCircle className="h-3 w-3" />최대 포지션은 0보다 커야 합니다</p>
                  )}
                </div>
                <div>
                  <Label className="text-xs">최대 일일 손실 (W)</Label>
                  <Input
                    data-testid="strategy-risk-maxDailyLoss"
                    aria-invalid={riskLimits.maxDailyLoss <= 0}
                    type="number"
                    min="0"
                    value={riskLimits.maxDailyLoss}
                    onChange={(e) => { const v = parseInt(e.target.value); if (!isNaN(v)) setRiskLimits({ ...riskLimits, maxDailyLoss: Math.abs(v) }) }}
                  />
                  {riskLimits.maxDailyLoss <= 0 && (
                    <p data-testid="strategy-risk-maxDailyLoss-hint" className="text-xs text-amber-600 dark:text-amber-400 mt-1 flex items-center gap-1"><AlertCircle className="h-3 w-3" />최대 일일 손실은 0보다 커야 합니다</p>
                  )}
                </div>
                <div>
                  <Label className="text-xs">최대 총 노출 (W)</Label>
                  <Input
                    data-testid="strategy-risk-maxTotalExposure"
                    aria-invalid={riskLimits.maxTotalExposure <= 0}
                    type="number"
                    min="0"
                    value={riskLimits.maxTotalExposure}
                    onChange={(e) => { const v = parseInt(e.target.value); if (!isNaN(v)) setRiskLimits({ ...riskLimits, maxTotalExposure: Math.abs(v) }) }}
                  />
                  {riskLimits.maxTotalExposure <= 0 && (
                    <p data-testid="strategy-risk-maxTotalExposure-hint" className="text-xs text-amber-600 dark:text-amber-400 mt-1 flex items-center gap-1"><AlertCircle className="h-3 w-3" />최대 총 노출은 0보다 커야 합니다</p>
                  )}
                </div>
                <div>
                  <Label className="text-xs">손절 (%)</Label>
                  <Input
                    data-testid="strategy-risk-stopLossPct"
                    aria-invalid={riskLimits.stopLossPct <= 0}
                    type="number"
                    step="0.1"
                    min="0"
                    value={riskLimits.stopLossPct}
                    onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) setRiskLimits({ ...riskLimits, stopLossPct: Math.abs(v) }) }}
                  />
                  {riskLimits.stopLossPct <= 0 && (
                    <p data-testid="strategy-risk-stopLossPct-hint" className="text-xs text-amber-600 dark:text-amber-400 mt-1 flex items-center gap-1"><AlertCircle className="h-3 w-3" />손절 비율은 0보다 커야 합니다</p>
                  )}
                </div>
                <div>
                  <Label className="text-xs">익절 (%)</Label>
                  <Input
                    data-testid="strategy-risk-takeProfitPct"
                    aria-invalid={riskLimits.takeProfitPct <= 0}
                    type="number"
                    step="0.1"
                    min="0"
                    value={riskLimits.takeProfitPct}
                    onChange={(e) => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) setRiskLimits({ ...riskLimits, takeProfitPct: Math.abs(v) }) }}
                  />
                  {riskLimits.takeProfitPct <= 0 && (
                    <p data-testid="strategy-risk-takeProfitPct-hint" className="text-xs text-amber-600 dark:text-amber-400 mt-1 flex items-center gap-1"><AlertCircle className="h-3 w-3" />익절 비율은 0보다 커야 합니다</p>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>

          <div className="flex justify-between">
            <Button variant="outline" onClick={() => setStep(1)}>
              <ArrowLeft className="h-4 w-4 mr-1" /> 이전
            </Button>
            <Button disabled={!canProceedStep2} onClick={() => setStep(3)}>
              검토 <ArrowRight className="h-4 w-4 ml-1" />
            </Button>
          </div>
        </div>
      )}

      {/* ============================================ */}
      {/* STEP 3: REVIEW & DEPLOY                      */}
      {/* ============================================ */}
      {step === 3 && (
        <div className="space-y-6">
          <h2 className="text-lg font-semibold">검토 & 배포</h2>

          <Card>
            <CardContent className="p-6 space-y-5">
              {/* Summary Row */}
              <div className="flex items-center gap-4">
                {typeDef && (
                  <div className={cn('w-12 h-12 rounded-xl flex items-center justify-center border', COLOR_MAP[typeDef.color])}>
                    <typeDef.icon className="h-6 w-6" />
                  </div>
                )}
                <div>
                  <h3 className="text-xl font-bold">{name}</h3>
                  <div className="flex items-center gap-2 mt-0.5">
                    {typeDef && (
                      <Badge variant="outline" className={cn('border', COLOR_MAP[typeDef.color])}>
                        {typeDef.label}
                      </Badge>
                    )}
                    <span className="text-xs text-muted-foreground">
                      종목 자동 선정
                    </span>
                  </div>
                </div>
              </div>

              {description && (
                <p className="text-sm text-muted-foreground border-l-2 pl-3">{description}</p>
              )}

              {/* Symbols */}
              <div>
                <p className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-2">종목</p>
                <p className="text-sm text-muted-foreground">시스템이 StockScreener + AI 추천으로 자동 선정</p>
              </div>

              {/* Parameters */}
              {Object.keys(parameters).length > 0 && (
                <div>
                  <p className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-2">파라미터</p>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                    {Object.entries(parameters).map(([k, v]) => (
                      <div key={k} className="flex justify-between items-center p-2 bg-muted/50 rounded-md text-sm">
                        <span className="text-muted-foreground">{k.replace(/_/g, ' ')}</span>
                        <span className="font-mono font-medium">{String(v)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Risk Limits */}
              <div>
                <p className="text-xs font-medium text-muted-foreground uppercase tracking-wider mb-2">리스크 한도</p>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {[
                    { label: '최대 포지션', value: `₩${riskLimits.maxPositionSize.toLocaleString()}` },
                    { label: '최대 일일 손실', value: `₩${riskLimits.maxDailyLoss.toLocaleString()}` },
                    { label: '최대 노출', value: `₩${riskLimits.maxTotalExposure.toLocaleString()}` },
                    { label: '손절', value: `${riskLimits.stopLossPct}%` },
                    { label: '익절', value: `${riskLimits.takeProfitPct}%` },
                  ].map(({ label, value }) => (
                    <div key={label} className="flex justify-between items-center p-2 bg-muted/50 rounded-md text-sm">
                      <span className="text-muted-foreground">{label}</span>
                      <span className="font-mono font-medium">{value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Error display */}
          {createMutation.isError && (
            <Card className="border-destructive/30 bg-destructive/5">
              <CardContent className="p-4 flex items-center gap-3">
                <AlertCircle className="h-5 w-5 text-destructive shrink-0" />
                <p className="text-sm text-destructive">
                  {createMutation.error instanceof Error ? createMutation.error.message : '전략 생성 실패'}
                </p>
              </CardContent>
            </Card>
          )}

          <div className="flex justify-between">
            <Button variant="outline" onClick={() => setStep(2)}>
              <ArrowLeft className="h-4 w-4 mr-1" /> 이전
            </Button>
            <Button
              disabled={!canSubmit || createMutation.isPending}
              onClick={() => createMutation.mutate({
                name,
                type: selectedType,
                description: description || undefined,
                symbols: [],
                parameters,
                riskLimits: riskLimits,
              })}
              className="gap-2"
            >
              {createMutation.isPending ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  생성 중...
                </>
              ) : (
                <>
                  <Rocket className="h-4 w-4" />
                  전략 배포
                </>
              )}
            </Button>
          </div>
        </div>
      )}
    </div>
    </ErrorBoundary>
  );
}
