/**
 * User Settings Store
 * 
 * Global state management for user preferences and settings.
 * Includes One-Click Trading mode, notifications, theme, etc.
 */
import React from 'react';
import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import { logger } from '@/lib/logger';

export interface UserSettings {
  // Account Settings
  accountNumber: string; // KIS account number
  
  // Trading Settings
  oneClickTrading: boolean;
  oneClickTradingConfirmation: boolean; // Show confirmation dialog even in one-click mode
  defaultOrderQuantity: number;
  defaultOrderType: 'MARKET' | 'LIMIT';
  slippageTolerance: number; // Percentage
  
  // UI Settings
  theme: 'light' | 'dark' | 'system';
  compactMode: boolean;
  showAdvancedMetrics: boolean;
  chartDefaultInterval: string;
  dashboardLayout: string; // JSON serialized layout
  
  // Notification Settings
  enableNotifications: boolean;
  notifyOnOrderFill: boolean;
  notifyOnPriceAlert: boolean;
  notifyOnNews: boolean;
  soundEnabled: boolean;
  
  // Performance Settings
  enableAnimations: boolean;
  maxWebSocketReconnectAttempts: number;
  chartRefreshRate: number; // milliseconds
  
  // Risk Management
  enableStopLoss: boolean;
  defaultStopLossPercent: number;
  enableTakeProfit: boolean;
  defaultTakeProfitPercent: number;
  maxPositionSize: number; // Percentage of portfolio
}

interface UserSettingsStore extends UserSettings {
  // Actions
  setOneClickTrading: (enabled: boolean) => void;
  toggleOneClickTrading: () => void;
  setTheme: (theme: UserSettings['theme']) => void;
  updateSettings: (updates: Partial<UserSettings>) => void;
  resetToDefaults: () => void;
}

/**
 * Default settings
 */
const defaultSettings: UserSettings = {
  // Account
  accountNumber: process.env.NEXT_PUBLIC_DEFAULT_ACCOUNT || '', // Set via KIS integration
  
  // Trading
  oneClickTrading: false,
  oneClickTradingConfirmation: true,
  defaultOrderQuantity: 100,
  defaultOrderType: 'LIMIT',
  slippageTolerance: 0.5,
  
  // UI
  theme: 'system',
  compactMode: false,
  showAdvancedMetrics: false,
  chartDefaultInterval: '1D',
  dashboardLayout: '',
  
  // Notifications
  enableNotifications: true,
  notifyOnOrderFill: true,
  notifyOnPriceAlert: true,
  notifyOnNews: false,
  soundEnabled: true,
  
  // Performance
  enableAnimations: true,
  maxWebSocketReconnectAttempts: 5,
  chartRefreshRate: 1000,
  
  // Risk Management
  enableStopLoss: false,
  defaultStopLossPercent: 2.0,
  enableTakeProfit: false,
  defaultTakeProfitPercent: 5.0,
  maxPositionSize: 10.0,
};

/**
 * User Settings Store
 */
export const useUserSettingsStore = create<UserSettingsStore>()(
  persist(
    (set) => ({
      ...defaultSettings,
      
      /**
       * Enable/disable one-click trading mode
       */
      setOneClickTrading: (enabled: boolean) => {
        // Show warning BEFORE enabling
        if (enabled && typeof window !== 'undefined') {
          const confirmed = window.confirm(
            '[WARN] 원클릭 트레이딩 모드\n\n' +
            '이 모드를 활성화하면 확인 대화상자 없이 즉시 주문이 실행됩니다.\n\n' +
            '주의해서 사용하세요. 활성화하시겠습니까?'
          );
          
          if (!confirmed) {
            return;
          }
        }
        
        set({ oneClickTrading: enabled });
        
        // Log for audit trail
        logger.info(`One-Click Trading: ${enabled ? 'ENABLED' : 'DISABLED'}`);
      },
      
      /**
       * Toggle one-click trading mode
       * Uses the safe setOneClickTrading path to ensure
       * users see a confirmation dialog when ENABLING.
       */
      toggleOneClickTrading: () => {
        const current = useUserSettingsStore.getState().oneClickTrading;
        // Delegate to setOneClickTrading so the safety confirmation fires
        useUserSettingsStore.getState().setOneClickTrading(!current);
      },
      
      /**
       * Set theme
       */
      setTheme: (theme: UserSettings['theme']) => {
        set({ theme });
        
        // Apply theme to document
        if (typeof document !== 'undefined') {
          if (theme === 'dark') {
            document.documentElement.classList.add('dark');
          } else if (theme === 'light') {
            document.documentElement.classList.remove('dark');
          } else {
            // System theme
            const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
            if (prefersDark) {
              document.documentElement.classList.add('dark');
            } else {
              document.documentElement.classList.remove('dark');
            }
          }
        }
      },
      
      /**
       * Update multiple settings at once
       */
      updateSettings: (updates: Partial<UserSettings>) => {
        set((state) => ({
          ...state,
          ...updates,
        }));
      },
      
      /**
       * Reset all settings to defaults
       */
      resetToDefaults: () => {
        set(defaultSettings);
        logger.info('Settings reset to defaults');
      },
    }),
    {
      name: 'user-settings-storage',
      skipHydration: true,
      storage: createJSONStorage(() => localStorage),
    }
  )
);

/**
 * Hook to check if one-click trading is enabled
 */
export function useOneClickTrading() {
  const oneClickTrading = useUserSettingsStore((state) => state.oneClickTrading);
  const oneClickTradingConfirmation = useUserSettingsStore(
    (state) => state.oneClickTradingConfirmation
  );
  
  return {
    enabled: oneClickTrading,
    showConfirmation: oneClickTradingConfirmation,
  };
}

/**
 * Hook to get theme
 */
export function useTheme() {
  const theme = useUserSettingsStore((state) => state.theme);
  const setTheme = useUserSettingsStore((state) => state.setTheme);
  
  return { theme, setTheme };
}

/**
 * One-Click Trading Badge Component
 */
export function OneClickTradingBadge({ className = '' }: { className?: string }) {
  const oneClickTrading = useUserSettingsStore((state) => state.oneClickTrading);
  const toggleOneClickTrading = useUserSettingsStore((state) => state.toggleOneClickTrading);
  
  if (!oneClickTrading) return null;
  
  return (
    <button
      onClick={toggleOneClickTrading}
      className={`flex items-center gap-2 px-3 py-1.5 bg-yellow-100 dark:bg-yellow-900/20 border border-yellow-300 dark:border-yellow-700 rounded-full text-xs font-medium text-yellow-800 dark:text-yellow-300 hover:bg-yellow-200 dark:hover:bg-yellow-900/30 transition-colors ${className}`}
      title="클릭하여 비활성화"
    >
      <span className="relative flex h-2 w-2">
        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-yellow-400 opacity-75" />
        <span className="relative inline-flex rounded-full h-2 w-2 bg-yellow-500" />
      </span>
      <span>1클릭 모드</span>
    </button>
  );
}

/**
 * Settings Panel Component
 */
export function SettingsPanel() {
  const settings = useUserSettingsStore();
  
  return (
    <div className="space-y-6 p-6">
      <h2 className="text-2xl font-bold">설정</h2>
      
      {/* Trading Settings */}
      <section>
        <h3 className="text-lg font-semibold mb-3">거래</h3>
        
        <div className="space-y-3">
          <label className="flex items-center justify-between">
            <span className="text-sm">1클릭 거래 (스캘핑 모드)</span>
            <input
              type="checkbox"
              checked={settings.oneClickTrading}
              onChange={(e) => settings.setOneClickTrading(e.target.checked)}
              className="rounded"
            />
          </label>
          
          {settings.oneClickTrading && (
            <label className="flex items-center justify-between pl-6">
              <span className="text-sm text-gray-600">확인 대화상자 표시</span>
              <input
                type="checkbox"
                checked={settings.oneClickTradingConfirmation}
                onChange={(e) =>
                  settings.updateSettings({
                    oneClickTradingConfirmation: e.target.checked,
                  })
                }
                className="rounded"
              />
            </label>
          )}
          
          <div className="flex items-center justify-between">
            <span className="text-sm">기본 주문 수량</span>
            <input
              type="number"
              value={settings.defaultOrderQuantity}
              onChange={(e) => {
                const v = parseInt(e.target.value)
                if (!isNaN(v) && v > 0) settings.updateSettings({ defaultOrderQuantity: v })
              }}
              className="w-24 px-2 py-1 border rounded"
              min="1"
            />
          </div>
        </div>
      </section>
      
      {/* UI Settings */}
      <section>
        <h3 className="text-lg font-semibold mb-3">외관</h3>
        
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-sm">테마</span>
            <select
              value={settings.theme}
              onChange={(e) => settings.setTheme(e.target.value as 'light' | 'dark' | 'system')}
              className="px-2 py-1 border rounded"
            >
              <option value="light">라이트</option>
              <option value="dark">다크</option>
              <option value="system">시스템</option>
            </select>
          </div>
          
          <label className="flex items-center justify-between">
            <span className="text-sm">컴팩트 모드</span>
            <input
              type="checkbox"
              checked={settings.compactMode}
              onChange={(e) => settings.updateSettings({ compactMode: e.target.checked })}
              className="rounded"
            />
          </label>
        </div>
      </section>
      
      {/* Reset */}
      <button
        onClick={settings.resetToDefaults}
        className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded transition-colors"
      >
        기본값으로 초기화
      </button>
    </div>
  );
}
