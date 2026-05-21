/**
 * Theme Configuration Store
 * Manages theme, density, and visual preferences
 */
import { create } from 'zustand';
import { persist, devtools } from 'zustand/middleware';

export type Theme = 'light' | 'dark' | 'bloomberg';
export type Density = 'compact' | 'normal' | 'comfortable';
export type ChartColorScheme = 'default' | 'colorblind' | 'monochrome';

interface ThemeState {
  // Theme settings
  theme: Theme;
  setTheme: (theme: Theme) => void;
  
  // Density settings
  density: Density;
  setDensity: (density: Density) => void;
  
  // Chart color scheme
  chartColorScheme: ChartColorScheme;
  setChartColorScheme: (scheme: ChartColorScheme) => void;
  
  // Font settings
  fontSize: number; // 12-20px
  setFontSize: (size: number) => void;
  
  // Animation preferences
  reduceMotion: boolean;
  setReduceMotion: (reduce: boolean) => void;
  
  // High contrast mode
  highContrast: boolean;
  setHighContrast: (enabled: boolean) => void;
  
  // Chart preferences
  chartDefaults: {
    gridLines: boolean;
    crosshair: boolean;
    volume: boolean;
  };
  setChartDefaults: (defaults: Partial<ThemeState['chartDefaults']>) => void;
}

export const useThemeStore = create<ThemeState>()(
  devtools(
    persist(
      (set) => ({
        // Initial state
        theme: 'dark',
        density: 'normal',
        chartColorScheme: 'default',
        fontSize: 14,
        reduceMotion: false,
        highContrast: false,
        chartDefaults: {
          gridLines: true,
          crosshair: true,
          volume: true,
        },
        
        // Actions
        setTheme: (theme) => set({ theme }),
        setDensity: (density) => set({ density }),
        setChartColorScheme: (chartColorScheme) => set({ chartColorScheme }),
        setFontSize: (fontSize) => set({ fontSize }),
        setReduceMotion: (reduceMotion) => set({ reduceMotion }),
        setHighContrast: (highContrast) => set({ highContrast }),
        setChartDefaults: (defaults) =>
          set((state) => ({
            chartDefaults: { ...state.chartDefaults, ...defaults },
          })),
      }),
      {
        name: 'theme-settings',
        skipHydration: true,
      }
    ),
    {
      name: 'ThemeStore',
    }
  )
);

/**
 * Apply theme to document
 */
export const applyTheme = (theme: Theme, highContrast: boolean) => {
  if (typeof document === 'undefined') return;
  
  const root = document.documentElement;
  
  // Remove all theme classes
  root.classList.remove('light', 'dark', 'bloomberg', 'high-contrast');
  
  // Add new theme
  root.classList.add(theme);
  
  // Add high contrast if enabled
  if (highContrast) {
    root.classList.add('high-contrast');
  }
};

/**
 * Apply density to document
 */
export const applyDensity = (density: Density) => {
  if (typeof document === 'undefined') return;
  
  const root = document.documentElement;
  
  // Remove all density classes
  root.classList.remove('density-compact', 'density-normal', 'density-comfortable');
  
  // Add new density
  root.classList.add(`density-${density}`);
};

/**
 * Apply font size
 */
export const applyFontSize = (fontSize: number) => {
  if (typeof document === 'undefined') return;
  
  const root = document.documentElement;
  root.style.fontSize = `${fontSize}px`;
};

/**
 * Apply reduce motion
 */
export const applyReduceMotion = (reduce: boolean) => {
  if (typeof document === 'undefined') return;
  
  const root = document.documentElement;
  
  if (reduce) {
    root.classList.add('reduce-motion');
  } else {
    root.classList.remove('reduce-motion');
  }
};
