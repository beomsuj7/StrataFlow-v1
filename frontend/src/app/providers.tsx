'use client'

import { QueryClientProvider } from '@tanstack/react-query'
import { ReactQueryDevtools } from '@tanstack/react-query-devtools'
import { ThemeProvider } from 'next-themes'
import { Toaster } from 'react-hot-toast'
import { getQueryClient } from '@/lib/query-client'
import { SocketProvider } from '@/lib/socket'
import { DensityProvider } from '@/lib/providers/density-provider'
import { WebVitalsInitializer } from '@/components/performance/WebVitalsInitializer'
import { PerformanceMonitor } from '@/lib/performance/performance-monitor'
import { StoreHydration } from '@/components/providers/store-hydration'
import { RealtimeStoreBridge } from '@/components/providers/RealtimeStoreBridge'
import { ConnectionMonitorBridge } from '@/components/providers/ConnectionMonitorBridge'
import { PreferencesSyncBridge } from '@/components/providers/PreferencesSyncBridge'
import { I18nProvider } from '@/lib/i18n'

export function Providers({ children }: { children: React.ReactNode }) {
  const queryClient = getQueryClient()

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider
        attribute="class"
        defaultTheme="dark"
        enableSystem={false}
        disableTransitionOnChange
      >
        <DensityProvider defaultMode="compact">
          <I18nProvider>
            <SocketProvider url={process.env.NEXT_PUBLIC_WS_URL}>
            <ConnectionMonitorBridge />
            <RealtimeStoreBridge />
              <StoreHydration />
              <PreferencesSyncBridge />
              <WebVitalsInitializer />
              <PerformanceMonitor />
              {children}
              <Toaster
                position="top-right"
                toastOptions={{
                  duration: 4000,
                  style: {
                    background: 'hsl(var(--background))',
                    color: 'hsl(var(--foreground))',
                    border: '1px solid hsl(var(--border))',
                  },
                  success: {
                    iconTheme: {
                      primary: '#10b981',
                      secondary: 'white',
                    },
                  },
                  error: {
                    iconTheme: {
                      primary: 'hsl(var(--destructive))',
                      secondary: 'white',
                    },
                  },
                }}
              />
          </SocketProvider>
          </I18nProvider>
        </DensityProvider>
      </ThemeProvider>
      {process.env.NODE_ENV === 'development' && (
        <ReactQueryDevtools initialIsOpen={false} />
      )}
    </QueryClientProvider>
  )
}
