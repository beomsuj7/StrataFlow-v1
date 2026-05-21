/**
 * Toast Notification Utilities
 * 
 * Simple toast notification helpers
 */

'use client'

type ToastType = 'success' | 'error' | 'warning' | 'info'

interface ToastOptions {
  title?: string
  description?: string
  duration?: number
  type?: ToastType
}

let toastId = 0
const toastListeners: Array<(toast: ToastNotification) => void> = []

interface ToastNotification {
  id: number
  title?: string
  description?: string
  type: ToastType
  duration: number
  timestamp: number
}

// Internal helper (not a hook)
function emitToast(options: ToastOptions): void {
  const notification: ToastNotification = {
    id: toastId++,
    title: options.title,
    description: options.description,
    type: options.type || 'info',
    duration: options.duration || 3000,
    timestamp: Date.now()
  }
  
  toastListeners.forEach(listener => listener(notification))
}

export function useToastActions() {
  return {
    success: (title: string, description?: string) => 
      emitToast({ title, description, type: 'success' }),
    error: (title: string, description?: string) => 
      emitToast({ title, description, type: 'error' }),
    warning: (title: string, description?: string) => 
      emitToast({ title, description, type: 'warning' }),
    info: (title: string, description?: string) => 
      emitToast({ title, description, type: 'info' }),
    toast: emitToast
  }
}

export function subscribeToToasts(listener: (toast: ToastNotification) => void) {
  toastListeners.push(listener)
  return () => {
    const index = toastListeners.indexOf(listener)
    if (index > -1) {
      toastListeners.splice(index, 1)
    }
  }
}

// Global toast functions (non-React contexts)
export const toast = {
  success: (title: string, description?: string) => 
    emitToast({ title, description, type: 'success' }),
  error: (title: string, description?: string) => 
    emitToast({ title, description, type: 'error' }),
  warning: (title: string, description?: string) => 
    emitToast({ title, description, type: 'warning' }),
  info: (title: string, description?: string) => 
    emitToast({ title, description, type: 'info' }),
}
