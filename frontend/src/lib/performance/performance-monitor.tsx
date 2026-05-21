/**
 * Performance Monitor Component
 * Real-time FPS counter and performance metrics display for development
 */
'use client';

import React, { useEffect, useState } from 'react';
import { Activity } from 'lucide-react';

interface PerformanceMetrics {
  fps: number;
  memory?: {
    used: number;
    total: number;
  };
  renderCount: number;
}

export const PerformanceMonitor: React.FC = () => {
  const [metrics, setMetrics] = useState<PerformanceMetrics>({
    fps: 0,
    renderCount: 0,
  });
  const [isVisible, setIsVisible] = useState(false);
  
  useEffect(() => {
    // Only show in development
    if (process.env.NODE_ENV !== 'development') return;
    
    let frameCount = 0;
    let lastTime = performance.now();
    let animationFrameId: number;
    
    const measureFPS = () => {
      frameCount++;
      const currentTime = performance.now();
      
      if (currentTime >= lastTime + 1000) {
        const fps = Math.round((frameCount * 1000) / (currentTime - lastTime));
        frameCount = 0;
        lastTime = currentTime;
        
        setMetrics((prev) => ({
          ...prev,
          fps,
          memory: (performance as any).memory
            ? {
                used: Math.round((performance as any).memory.usedJSHeapSize / 1048576),
                total: Math.round((performance as any).memory.totalJSHeapSize / 1048576),
              }
            : undefined,
          renderCount: prev.renderCount + 1,
        }));
      }
      
      animationFrameId = requestAnimationFrame(measureFPS);
    };
    
    animationFrameId = requestAnimationFrame(measureFPS);
    
    // Toggle visibility with Ctrl + Shift + P
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && e.key === 'P') {
        setIsVisible((prev) => !prev);
      }
    };
    
    window.addEventListener('keydown', handleKeyDown);
    
    return () => {
      cancelAnimationFrame(animationFrameId);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, []);
  
  if (process.env.NODE_ENV !== 'development' || !isVisible) {
    return null;
  }
  
  const fpsColor =
    metrics.fps >= 55
      ? 'text-green-500'
      : metrics.fps >= 30
      ? 'text-yellow-500'
      : 'text-red-500';
  
  return (
    <div className="fixed bottom-4 right-4 z-50 bg-black/90 text-white p-3 rounded-lg font-mono text-xs shadow-xl border border-gray-700">
      <div className="flex items-center gap-2 mb-2">
        <Activity className="w-4 h-4" />
        <span className="font-semibold">성능 모니터</span>
      </div>
      
      <div className="space-y-1">
        <div className="flex justify-between gap-4">
          <span>프레임:</span>
          <span className={fpsColor}>{metrics.fps}</span>
        </div>
        
        {metrics.memory && (
          <div className="flex justify-between gap-4">
            <span>메모리:</span>
            <span>
              {metrics.memory.used} / {metrics.memory.total} MB
            </span>
          </div>
        )}
        
        <div className="flex justify-between gap-4">
          <span>렌더링:</span>
          <span>{metrics.renderCount}</span>
        </div>
      </div>
      
      <div className="mt-2 pt-2 border-t border-gray-700 text-gray-400">
        Ctrl+Shift+P로 토글
      </div>
    </div>
  );
};

/**
 * Hook to measure component render performance
 */
export const useRenderPerformance = (componentName: string) => {
  useEffect(() => {
    if (process.env.NODE_ENV !== 'development') return;
    
    const startTime = performance.now();
    
    return () => {
      const endTime = performance.now();
      const duration = endTime - startTime;
      
      if (duration > 16) {
        // Warn if render takes longer than 1 frame (16ms at 60fps)
        console.warn(
          `[Performance] ${componentName} render took ${duration.toFixed(2)}ms (> 16ms)`
        );
      }
    };
  });
};

/**
 * Hook to detect slow renders
 */
export const useSlowRenderDetection = (threshold = 16) => {
  const renderCountRef = React.useRef(0);
  
  useEffect(() => {
    if (process.env.NODE_ENV !== 'development') return;
    
    renderCountRef.current++;
    const currentCount = renderCountRef.current;
    const startTime = performance.now();
    
    return () => {
      const duration = performance.now() - startTime;
      if (duration > threshold) {
        console.warn(
          `[Slow Render] Render #${currentCount} took ${duration.toFixed(2)}ms`
        );
      }
    };
  });
};
