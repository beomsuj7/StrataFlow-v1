import { create } from 'zustand'
import { devtools, persist } from 'zustand/middleware'
import { immer } from 'zustand/middleware/immer'

interface UIState {
  // Sidebar
  sidebarCollapsed: boolean
  sidebarOpen: boolean // Mobile sidebar
  
  // Theme
  theme: 'light' | 'dark' | 'system'
  
  // Notifications
  notifications: Notification[]
  unreadCount: number
  
  // Actions
  toggleSidebar: () => void
  setSidebarOpen: (open: boolean) => void
  setTheme: (theme: 'light' | 'dark' | 'system') => void
  addNotification: (notification: Omit<Notification, 'id' | 'timestamp' | 'read'>) => void
  markNotificationRead: (id: string) => void
  clearNotifications: () => void
}

interface Notification {
  id: string
  type: 'info' | 'success' | 'warning' | 'error'
  title: string
  message: string
  timestamp: string
  read: boolean
}

export const useUIStore = create<UIState>()(
  devtools(
    persist(
      immer((set) => ({
        sidebarCollapsed: false,
        sidebarOpen: false,
        theme: 'system',
        notifications: [],
        unreadCount: 0,
        
        toggleSidebar: () =>
          set((state) => {
            state.sidebarCollapsed = !state.sidebarCollapsed
          }),
        
        setSidebarOpen: (open) =>
          set((state) => {
            state.sidebarOpen = open
          }),
        
        setTheme: (theme) =>
          set((state) => {
            state.theme = theme
          }),
        
        addNotification: (notification) =>
          set((state) => {
            const newNotification: Notification = {
              ...notification,
              id: crypto.randomUUID(),
              timestamp: new Date().toISOString(),
              read: false,
            }
            state.notifications.unshift(newNotification)
            // Cap at 100 to prevent unbounded memory growth
            if (state.notifications.length > 100) {
              state.notifications.length = 100
            }
            state.unreadCount += 1
          }),
        
        markNotificationRead: (id) =>
          set((state) => {
            const notification = state.notifications.find((n) => n.id === id)
            if (notification && !notification.read) {
              notification.read = true
              state.unreadCount = Math.max(0, state.unreadCount - 1)
            }
          }),
        
        clearNotifications: () =>
          set((state) => {
            state.notifications = []
            state.unreadCount = 0
          }),
      })),
      {
        name: 'ui-storage',
        skipHydration: true,
        partialize: (state) => ({
          sidebarCollapsed: state.sidebarCollapsed,
          theme: state.theme,
        }),
      }
    ),
    { name: 'UIStore' }
  )
)
