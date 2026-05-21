/**
 * Web Vitals Initializer
 * Client component to initialize performance monitoring
 */
'use client';

import { useEffect } from 'react';
import { initWebVitals } from '@/lib/performance/web-vitals';

export function WebVitalsInitializer() {
  useEffect(() => {
    initWebVitals();
  }, []);
  
  return null;
}
