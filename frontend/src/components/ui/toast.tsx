/**
 * Toast Notification System
 * 
 * Provides user feedback for actions, errors, and success states
 * with elegant animations and auto-dismiss functionality
 */

'use client'

import React, { createContext, useContext, useState, useCallback, useEffect } from 'react'
import { X, CheckCircle, AlertCircle, Info, AlertTriangle } from 'lucide-react'

type ToastType = 'success' | 'error' | 'info' | 'warning'

interface Toast {
  id: string
  type: ToastType
  title: string
  message?: string
  duration?: number
  priority?: number // Higher priority = shown first
  action?: {
    label: string
    onClick: () => void
  }
  dismissible?: boolean
}

interface ToastContextValue {
  toasts: Toast[]
  showToast: (toast: Omit<Toast, 'id'>) => void
  dismissToast: (id: string) => void
  clearAll: () => void
}

const ToastContext = createContext<ToastContextValue | undefined>(undefined)

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) {
    throw new Error('useToast must be used within ToastProvider')
  }
  return context
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const MAX_TOASTS = 5

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((toast) => toast.id !== id))
  }, [])

  const showToast = useCallback((toast: Omit<Toast, 'id'>) => {
    const id = crypto.randomUUID()
    const newToast = { 
      ...toast, 
      id,
      priority: toast.priority ?? 0,
      dismissible: toast.dismissible ?? true,
    }
    
    setToasts((prev) => {
      // Remove oldest toast if at max capacity
      const toastsToKeep = prev.length >= MAX_TOASTS ? prev.slice(1) : prev
      
      // Add new toast and sort by priority (higher first) then by recency
      return [...toastsToKeep, newToast].sort((a, b) => {
        if (a.priority !== b.priority) {
          return (b.priority ?? 0) - (a.priority ?? 0)
        }
        return 0 // Keep insertion order for same priority
      })
    })

    // Auto-dismiss after duration (default 5 seconds)
    const duration = toast.duration ?? 5000
    if (duration > 0) {
      setTimeout(() => {
        dismissToast(id)
      }, duration)
    }
  }, [dismissToast])

  const clearAll = useCallback(() => {
    setToasts([])
  }, [])

  return (
    <ToastContext.Provider value={{ toasts, showToast, dismissToast, clearAll }}>
      {children}
      <ToastContainer toasts={toasts} onDismiss={dismissToast} onClearAll={clearAll} />
    </ToastContext.Provider>
  )
}

function ToastContainer({ 
  toasts, 
  onDismiss,
  onClearAll
}: { 
  toasts: Toast[]
  onDismiss: (id: string) => void
  onClearAll: () => void
}) {
  return (
    <div className="fixed top-4 right-4 z-50 flex flex-col gap-2 max-w-md w-full pointer-events-none">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
      ))}
      
      {/* Clear All Button (when multiple toasts) */}
      {toasts.length > 1 && (
        <button
          onClick={onClearAll}
          className="pointer-events-auto mt-1 w-full px-3 py-1.5 bg-gray-800 hover:bg-gray-700 text-white text-xs rounded transition-colors text-center shadow-md"
        >
          Clear All ({toasts.length})
        </button>
      )}
    </div>
  )
}

function ToastItem({ 
  toast, 
  onDismiss 
}: { 
  toast: Toast
  onDismiss: (id: string) => void 
}) {
  const [isExiting, setIsExiting] = useState(false)

  const handleDismiss = () => {
    setIsExiting(true)
    setTimeout(() => onDismiss(toast.id), 300)
  }

  const icons = {
    success: <CheckCircle className="w-5 h-5 text-green-500" />,
    error: <AlertCircle className="w-5 h-5 text-red-500" />,
    warning: <AlertTriangle className="w-5 h-5 text-yellow-500" />,
    info: <Info className="w-5 h-5 text-blue-500" />,
  }

  const colors = {
    success: 'bg-green-50 dark:bg-green-900/20 border-green-200 dark:border-green-800',
    error: 'bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800',
    warning: 'bg-yellow-50 dark:bg-yellow-900/20 border-yellow-200 dark:border-yellow-800',
    info: 'bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800',
  }

  return (
    <div
      className={`
        pointer-events-auto
        flex items-start gap-3 p-4 rounded-lg border shadow-lg
        ${colors[toast.type]}
        ${isExiting 
          ? 'animate-slide-out-right' 
          : 'animate-slide-in-right'
        }
      `}
      role="alert"
      aria-live="polite"
    >
      <div className="flex-shrink-0 mt-0.5">
        {icons[toast.type]}
      </div>
      
      <div className="flex-1 min-w-0">
        <h4 className="font-semibold text-sm text-gray-900 dark:text-gray-100">
          {toast.title}
        </h4>
        {toast.message && (
          <p className="mt-1 text-sm text-gray-600 dark:text-gray-300">
            {toast.message}
          </p>
        )}
        
        {/* Action Button */}
        {toast.action && (
          <button
            onClick={() => {
              toast.action!.onClick()
              handleDismiss()
            }}
            className="mt-2 text-sm font-medium text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
          >
            {toast.action.label}
          </button>
        )}
      </div>
      
      {toast.dismissible && (
        <button
          onClick={handleDismiss}
          className="flex-shrink-0 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors"
          aria-label="알림 닫기"
        >
          <X className="w-4 h-4" />
        </button>
      )}
      
      {/* Progress Bar (for auto-dismissing toasts) */}
      {toast.duration && toast.duration > 0 && (
        <div className="absolute bottom-0 left-0 right-0 h-1 bg-gray-200 dark:bg-gray-700 rounded-b-lg overflow-hidden">
          <div
            className="h-full bg-current opacity-30"
            style={{
              animation: `toast-progress ${toast.duration}ms linear forwards`,
            }}
          />
        </div>
      )}
    </div>
  )
}

/**
 * Helper hook for common toast patterns
 */
export function useToastActions() {
  const { showToast } = useToast()

  return {
    success: (title: string, message?: string) => 
      showToast({ type: 'success', title, message }),
    
    error: (title: string, message?: string) => 
      showToast({ type: 'error', title, message, duration: 7000, priority: 10 }),
    
    warning: (title: string, message?: string) => 
      showToast({ type: 'warning', title, message, priority: 5 }),
    
    info: (title: string, message?: string) => 
      showToast({ type: 'info', title, message }),
    
    promise: async <T,>(
      promise: Promise<T>,
      messages: {
        loading: string
        success: string
        error: string
      }
    ): Promise<T> => {
      const loadingId = crypto.randomUUID()
      
      showToast({ 
        type: 'info', 
        title: messages.loading,
        duration: 0  // Don't auto-dismiss
      })

      try {
        const result = await promise
        showToast({ 
          type: 'success', 
          title: messages.success 
        })
        return result
      } catch (error) {
        showToast({ 
          type: 'error', 
          title: messages.error,
          message: error instanceof Error ? error.message : '오류가 발생했습니다',
          priority: 10
        })
        throw error
      }
    }
  }
}

/**
 * Add toast progress animation to global styles
 */
if (typeof document !== 'undefined' && !document.getElementById('toast-progress-styles')) {
  const style = document.createElement('style')
  style.id = 'toast-progress-styles'
  style.textContent = `
    @keyframes toast-progress {
      from {
        width: 100%;
      }
      to {
        width: 0%;
      }
    }
  `
  document.head.appendChild(style)
}
