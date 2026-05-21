'use client'

import React, { Component, ReactNode, ErrorInfo } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { AlertTriangle, RefreshCw, Home, Bug, ChevronDown, ChevronUp } from 'lucide-react'
import { systemApi } from '@/lib/api'

// ============================================
// Types
// ============================================

export interface ErrorBoundaryProps {
  children: ReactNode
  fallback?: ReactNode
  onError?: (error: Error, errorInfo: ErrorInfo) => void
  resetKeys?: Array<string | number>
  name?: string
  showDetails?: boolean
}

export interface ErrorBoundaryState {
  hasError: boolean
  error: Error | null
  errorInfo: ErrorInfo | null
  errorCount: number
  showStackTrace: boolean
}

// ============================================
// Component: ErrorBoundary
// ============================================

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props)
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
      errorCount: 0,
      showStackTrace: false,
    }
  }

  static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return {
      hasError: true,
      error,
    }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    this.setState((prevState) => ({
      errorInfo,
      errorCount: prevState.errorCount + 1,
    }))

    if (this.props.onError) {
      this.props.onError(error, errorInfo)
    }

    // Report to backend error monitoring
    systemApi.reportClientError({
      message: error.message,
      stack: error.stack,
      component_name: this.props.name || 'ErrorBoundary',
      url: globalThis.window ? globalThis.window.location.href : undefined,
      user_agent: globalThis.navigator ? globalThis.navigator.userAgent : undefined,
      timestamp: new Date().toISOString(),
    }).catch(() => {
      // Silently ignore reporting failures to avoid error loops
    })

    // Log to console in development
    if (process.env.NODE_ENV === 'development') {
      console.error('ErrorBoundary caught an error:', error, errorInfo)
    }
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps) {
    // Reset error boundary if resetKeys changed
    if (
      this.props.resetKeys &&
      prevProps.resetKeys &&
      this.props.resetKeys.some((key, index) => key !== prevProps.resetKeys![index])
    ) {
      this.resetErrorBoundary()
    }
  }

  resetErrorBoundary = () => {
    this.setState({
      hasError: false,
      error: null,
      errorInfo: null,
      showStackTrace: false,
    })
  }

  toggleStackTrace = () => {
    this.setState((prevState) => ({
      showStackTrace: !prevState.showStackTrace,
    }))
  }

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) {
        return this.props.fallback
      }

      return (
        <ErrorFallback
          error={this.state.error}
          errorInfo={this.state.errorInfo}
          errorCount={this.state.errorCount}
          onReset={this.resetErrorBoundary}
          name={this.props.name}
          showDetails={this.props.showDetails}
          showStackTrace={this.state.showStackTrace}
          onToggleStackTrace={this.toggleStackTrace}
        />
      )
    }

    return this.props.children
  }
}

// ============================================
// Component: ErrorFallback
// ============================================

export interface ErrorFallbackProps {
  error: Error | null
  errorInfo: ErrorInfo | null
  errorCount: number
  onReset: () => void
  name?: string
  showDetails?: boolean
  showStackTrace?: boolean
  onToggleStackTrace?: () => void
}

export function ErrorFallback({
  error,
  errorInfo,
  errorCount,
  onReset,
  name,
  showDetails = true,
  showStackTrace = false,
  onToggleStackTrace,
}: ErrorFallbackProps) {
  return (
    <Card className="border-red-300 dark:border-red-800 bg-red-50 dark:bg-red-900/10">
      <CardHeader>
        <div className="flex items-center gap-2">
          <AlertTriangle className="text-red-600 dark:text-red-400" size={24} />
          <CardTitle className="text-red-900 dark:text-red-100">
            {name ? `${name} 오류` : '문제가 발생했습니다'}
          </CardTitle>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {error && (
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Badge variant="destructive">{error.name}</Badge>
              {errorCount > 1 && (
                <Badge variant="outline" className="text-red-600 dark:text-red-400">
                  {errorCount}회 발생
                </Badge>
              )}
            </div>
            <p className="text-sm text-red-800 dark:text-red-200 font-mono break-words">
              {error.message}
            </p>
          </div>
        )}

        {showDetails && errorInfo && (
          <div className="space-y-2">
            <button
              onClick={onToggleStackTrace}
              className="flex items-center gap-2 text-sm text-red-700 dark:text-red-300 hover:underline"
            >
              <span>스택 트레이스</span>
              {showStackTrace ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            </button>

            {showStackTrace && (
              <div className="bg-red-100 dark:bg-red-900/20 p-3 rounded border border-red-300 dark:border-red-800 overflow-x-auto">
                <pre className="text-xs text-red-900 dark:text-red-100 whitespace-pre-wrap">
                  {errorInfo.componentStack}
                </pre>
              </div>
            )}
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <Button onClick={onReset} variant="default" className="bg-red-600 hover:bg-red-700">
            <RefreshCw size={16} className="mr-2" />
            다시 시도
          </Button>

          <Button
            onClick={() => {
              window.location.href = '/'
            }}
            variant="outline"
          >
            <Home size={16} className="mr-2" />
            홈으로
          </Button>

          {process.env.NODE_ENV === 'development' && (
            <Button
              onClick={() => {
                if (error) {
                  console.error('Error:', error)
                  console.error('Error Info:', errorInfo)
                }
              }}
              variant="ghost"
            >
              <Bug size={16} className="mr-2" />
              콘솔에 기록
            </Button>
          )}
        </div>

        <p className="text-xs text-red-600 dark:text-red-400">
          이 문제가 계속되면 지원팀에 문의해 주세요.
        </p>
      </CardContent>
    </Card>
  )
}

// ============================================
// Component: WidgetErrorBoundary
// ============================================

export interface WidgetErrorBoundaryProps {
  widgetName: string
  children: ReactNode
  onError?: (error: Error, errorInfo: ErrorInfo) => void
}

export function WidgetErrorBoundary({ widgetName, children, onError }: WidgetErrorBoundaryProps) {
  return (
    <ErrorBoundary
      name={widgetName}
      showDetails={false}
      onError={onError}
      fallback={
        <Card className="border-yellow-300 dark:border-yellow-800 bg-yellow-50 dark:bg-yellow-900/10 h-full">
          <CardContent className="flex flex-col items-center justify-center h-full p-6 space-y-4">
            <AlertTriangle className="text-yellow-600 dark:text-yellow-400" size={48} />
            <div className="text-center">
              <h3 className="font-semibold text-yellow-900 dark:text-yellow-100 mb-2">
                {widgetName} 위젯 오류
              </h3>
              <p className="text-sm text-yellow-700 dark:text-yellow-300 mb-4">
                이 위젯에 오류가 발생하여 표시할 수 없습니다.
              </p>
              <Button
                onClick={() => window.location.reload()}
                variant="outline"
                size="sm"
                className="border-yellow-600 text-yellow-600 hover:bg-yellow-100 dark:border-yellow-400 dark:text-yellow-400 dark:hover:bg-yellow-900/20"
              >
                <RefreshCw size={16} className="mr-2" />
                위젯 새로고침
              </Button>
            </div>
          </CardContent>
        </Card>
      }
    >
      {children}
    </ErrorBoundary>
  )
}

// ============================================
// Hook: useErrorHandler
// ============================================

export function useErrorHandler() {
  const [error, setError] = React.useState<Error | null>(null)

  React.useEffect(() => {
    if (error) {
      throw error
    }
  }, [error])

  const handleError = React.useCallback((err: Error | unknown) => {
    if (err instanceof Error) {
      setError(err)
    } else {
      setError(new Error(String(err)))
    }
  }, [])

  const resetError = React.useCallback(() => {
    setError(null)
  }, [])

  return { handleError, resetError }
}

// ============================================
// Component: ErrorBoundaryDemo
// ============================================

export function ErrorBoundaryDemo() {
  const [shouldError, setShouldError] = React.useState(false)

  const ThrowError = () => {
    if (shouldError) {
      throw new Error('이것은 테스트용 시뮬레이션 오류입니다!')
    }
    return (
      <Card>
        <CardHeader>
          <CardTitle>정상 동작 중인 컴포넌트</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
            이 컴포넌트는 정상적으로 작동 중입니다. 아래 버튼을 눌러 오류를 시뮬레이션하세요.
          </p>
          <Button onClick={() => setShouldError(true)} variant="destructive">
            오류 발생
          </Button>
        </CardContent>
      </Card>
    )
  }

  return (
    <div className="space-y-4 p-4">
      <Card>
        <CardHeader>
          <CardTitle>오류 경계 데모</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-gray-600 dark:text-gray-400">
            이 데모는 오류 경계가 오류를 어떻게 잡아내고 우아하게 표시하는지 보여줍니다.
          </p>
        </CardContent>
      </Card>

      <ErrorBoundary
        name="Demo Component"
        showDetails={true}
        onError={(error, errorInfo) => {
          if (process.env.NODE_ENV === 'development') console.log('Error caught by boundary:', error, errorInfo)
        }}
        resetKeys={[shouldError ? 1 : 0]}
      >
        <ThrowError />
      </ErrorBoundary>

      {shouldError && (
        <Button
          onClick={() => setShouldError(false)}
          variant="outline"
          className="w-full"
        >
          데모 초기화
        </Button>
      )}
    </div>
  )
}

// ============================================
// Component: WidgetGridWithErrorBoundaries
// ============================================

export interface WidgetConfig {
  id: string
  name: string
  component: ReactNode
}

export interface WidgetGridWithErrorBoundariesProps {
  widgets: WidgetConfig[]
  onWidgetError?: (widgetId: string, error: Error) => void
}

export function WidgetGridWithErrorBoundaries({
  widgets,
  onWidgetError,
}: WidgetGridWithErrorBoundariesProps) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 p-4">
      {widgets.map((widget) => (
        <WidgetErrorBoundary
          key={widget.id}
          widgetName={widget.name}
          onError={(error) => {
            if (onWidgetError) {
              onWidgetError(widget.id, error)
            }
          }}
        >
          {widget.component}
        </WidgetErrorBoundary>
      ))}
    </div>
  )
}

// ============================================
// Component: WidgetErrorBoundaryDemo
// ============================================

export function WidgetErrorBoundaryDemo() {
  const [errorWidgets, setErrorWidgets] = React.useState<string[]>([])

  const GoodWidget = ({ name }: { name: string }) => (
    <Card className="h-64">
      <CardHeader>
        <CardTitle>{name}</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-gray-600 dark:text-gray-400">
          This widget is working correctly.
        </p>
      </CardContent>
    </Card>
  )

  const BadWidget = ({ name }: { name: string }) => {
    throw new Error(`${name} encountered an error!`)
  }

  const widgets: WidgetConfig[] = [
    {
      id: 'chart',
      name: 'Chart',
      component: <GoodWidget name="Chart" />,
    },
    {
      id: `orderbook-${errorWidgets.includes('orderbook') ? 'error' : 'ok'}`,
      name: 'Order Book',
      component: errorWidgets.includes('orderbook') ? (
        <BadWidget name="Order Book" />
      ) : (
        <GoodWidget name="Order Book" />
      ),
    },
    {
      id: 'positions',
      name: 'Positions',
      component: <GoodWidget name="Positions" />,
    },
    {
      id: `watchlist-${errorWidgets.includes('watchlist') ? 'error' : 'ok'}`,
      name: 'Watchlist',
      component: errorWidgets.includes('watchlist') ? (
        <BadWidget name="Watchlist" />
      ) : (
        <GoodWidget name="Watchlist" />
      ),
    },
    {
      id: 'news',
      name: 'News',
      component: <GoodWidget name="News" />,
    },
    {
      id: 'backtest',
      name: 'Backtest',
      component: <GoodWidget name="Backtest" />,
    },
  ]

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Widget Error Boundary Demo</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-gray-600 dark:text-gray-400">
            Simulate errors in individual widgets without breaking the entire dashboard.
          </p>

          <div className="flex flex-wrap gap-2">
            <Button
              onClick={() => setErrorWidgets(['orderbook'])}
              variant="destructive"
              size="sm"
            >
              Break Order Book
            </Button>
            <Button
              onClick={() => setErrorWidgets(['watchlist'])}
              variant="destructive"
              size="sm"
            >
              Break Watchlist
            </Button>
            <Button
              onClick={() => setErrorWidgets(['orderbook', 'watchlist'])}
              variant="destructive"
              size="sm"
            >
              Break Both
            </Button>
            <Button onClick={() => setErrorWidgets([])} variant="outline" size="sm">
              Reset All
            </Button>
          </div>
        </CardContent>
      </Card>

      <WidgetGridWithErrorBoundaries
        widgets={widgets}
        onWidgetError={(widgetId, error) => {
          if (process.env.NODE_ENV === 'development') console.log(`Widget ${widgetId} error:`, error)
        }}
      />
    </div>
  )
}
