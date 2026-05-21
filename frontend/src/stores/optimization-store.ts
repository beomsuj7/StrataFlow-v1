/**
 * Optimization Store - Strategy parameter optimization state management
 * Manages optimization runs, results, and progress tracking
 */
import { create } from 'zustand';
import { devtools } from 'zustand/middleware';

export interface OptimizationResult {
  parameters: Record<string, number>;
  metrics: {
    sharpe_ratio: number;
    total_return: number;
    max_drawdown: number;
    win_rate: number;
    profit_factor?: number;
    total_trades?: number;
  };
  equity_curve?: Array<{ date: string; value: number }>;
}

export interface OptimizationTask {
  id: string;
  strategy_id: number;
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress: number; // 0-100
  total_combinations: number;
  completed_combinations: number;
  started_at: string;
  completed_at?: string;
  error?: string;
}

interface OptimizationStore {
  // Current optimization run
  currentTask: OptimizationTask | null;
  isRunning: boolean;
  progress: number; // 0-100
  
  // Results
  results: OptimizationResult[];
  selectedResult: OptimizationResult | null;
  bestResult: OptimizationResult | null;
  
  // Optimization parameters
  parameterRanges: Record<string, { min: number; max: number; step: number }>;
  optimizationMetric: 'sharpe_ratio' | 'total_return' | 'win_rate';
  
  // Actions
  startOptimization: (task: OptimizationTask) => void;
  updateProgress: (progress: number, completedCombinations: number) => void;
  setResults: (results: OptimizationResult[]) => void;
  selectResult: (result: OptimizationResult | null) => void;
  completeOptimization: () => void;
  failOptimization: (error: string) => void;
  resetOptimization: () => void;
  setParameterRanges: (ranges: Record<string, { min: number; max: number; step: number }>) => void;
  setOptimizationMetric: (metric: 'sharpe_ratio' | 'total_return' | 'win_rate') => void;
}

export const useOptimizationStore = create<OptimizationStore>()(
  devtools(
    (set, get) => ({
      // Initial state
      currentTask: null,
      isRunning: false,
      progress: 0,
      results: [],
      selectedResult: null,
      bestResult: null,
      parameterRanges: {},
      optimizationMetric: 'sharpe_ratio',
      
      // Actions
      startOptimization: (task) => {
        set({
          currentTask: task,
          isRunning: true,
          progress: 0,
          results: [],
          selectedResult: null,
          bestResult: null,
        });
      },
      
      updateProgress: (progress, completedCombinations) => {
        const { currentTask } = get();
        if (currentTask) {
          set({
            progress,
            currentTask: {
              ...currentTask,
              progress,
              completed_combinations: completedCombinations,
            },
          });
        }
      },
      
      setResults: (results) => {
        // Find best result based on current metric
        const { optimizationMetric } = get();
        let bestResult: OptimizationResult | null = null;
        
        if (results.length > 0) {
          bestResult = results.reduce((best, current) => {
            return current.metrics[optimizationMetric] > best.metrics[optimizationMetric]
              ? current
              : best;
          });
        }
        
        set({ results, bestResult });
      },
      
      selectResult: (result) => {
        set({ selectedResult: result });
      },
      
      completeOptimization: () => {
        const { currentTask } = get();
        if (currentTask) {
          set({
            currentTask: {
              ...currentTask,
              status: 'completed',
              progress: 100,
              completed_at: new Date().toISOString(),
            },
            isRunning: false,
            progress: 100,
          });
        }
      },
      
      failOptimization: (error) => {
        const { currentTask } = get();
        if (currentTask) {
          set({
            currentTask: {
              ...currentTask,
              status: 'failed',
              error,
              completed_at: new Date().toISOString(),
            },
            isRunning: false,
          });
        }
      },
      
      resetOptimization: () => {
        set({
          currentTask: null,
          isRunning: false,
          progress: 0,
          results: [],
          selectedResult: null,
          bestResult: null,
        });
      },
      
      setParameterRanges: (ranges) => {
        set({ parameterRanges: ranges });
      },
      
      setOptimizationMetric: (metric) => {
        set({ optimizationMetric: metric });
        
        // Recalculate best result with new metric
        const { results } = get();
        if (results.length > 0) {
          const bestResult = results.reduce((best, current) => {
            return current.metrics[metric] > best.metrics[metric] ? current : best;
          });
          set({ bestResult });
        }
      },
    }),
    { name: 'OptimizationStore' }
  )
);
