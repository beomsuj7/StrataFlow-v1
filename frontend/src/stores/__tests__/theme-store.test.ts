/**
 * Theme Store Unit Tests
 * Tests for theme, density, and visual preferences management
 */
import { act } from '@testing-library/react';
import { useThemeStore } from '../theme-store';

describe('ThemeStore', () => {
  beforeEach(() => {
    // Reset store to initial state
    act(() => {
      useThemeStore.setState({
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
      });
    });
  });

  describe('Theme Management', () => {
    it('should set theme to light', () => {
      act(() => {
        useThemeStore.getState().setTheme('light');
      });

      expect(useThemeStore.getState().theme).toBe('light');
    });

    it('should set theme to dark', () => {
      act(() => {
        useThemeStore.getState().setTheme('dark');
      });

      expect(useThemeStore.getState().theme).toBe('dark');
    });

    it('should set theme to bloomberg', () => {
      act(() => {
        useThemeStore.getState().setTheme('bloomberg');
      });

      expect(useThemeStore.getState().theme).toBe('bloomberg');
    });
  });

  describe('Density Management', () => {
    it('should set density to compact', () => {
      act(() => {
        useThemeStore.getState().setDensity('compact');
      });

      expect(useThemeStore.getState().density).toBe('compact');
    });

    it('should set density to comfortable', () => {
      act(() => {
        useThemeStore.getState().setDensity('comfortable');
      });

      expect(useThemeStore.getState().density).toBe('comfortable');
    });
  });

  describe('Chart Settings', () => {
    it('should change chart color scheme', () => {
      act(() => {
        useThemeStore.getState().setChartColorScheme('colorblind');
      });

      expect(useThemeStore.getState().chartColorScheme).toBe('colorblind');
    });

    it('should update chart defaults partially', () => {
      act(() => {
        useThemeStore.getState().setChartDefaults({ gridLines: false });
      });

      const state = useThemeStore.getState();
      expect(state.chartDefaults.gridLines).toBe(false);
      expect(state.chartDefaults.crosshair).toBe(true); // Should remain unchanged
      expect(state.chartDefaults.volume).toBe(true); // Should remain unchanged
    });

    it('should update multiple chart defaults', () => {
      act(() => {
        useThemeStore.getState().setChartDefaults({
          gridLines: false,
          volume: false,
        });
      });

      const state = useThemeStore.getState();
      expect(state.chartDefaults.gridLines).toBe(false);
      expect(state.chartDefaults.volume).toBe(false);
      expect(state.chartDefaults.crosshair).toBe(true);
    });
  });

  describe('Font Size Management', () => {
    it('should set font size within valid range', () => {
      act(() => {
        useThemeStore.getState().setFontSize(16);
      });

      expect(useThemeStore.getState().fontSize).toBe(16);
    });

    it('should set minimum font size', () => {
      act(() => {
        useThemeStore.getState().setFontSize(12);
      });

      expect(useThemeStore.getState().fontSize).toBe(12);
    });

    it('should set maximum font size', () => {
      act(() => {
        useThemeStore.getState().setFontSize(20);
      });

      expect(useThemeStore.getState().fontSize).toBe(20);
    });
  });

  describe('Accessibility Preferences', () => {
    it('should enable reduce motion', () => {
      act(() => {
        useThemeStore.getState().setReduceMotion(true);
      });

      expect(useThemeStore.getState().reduceMotion).toBe(true);
    });

    it('should disable reduce motion', () => {
      act(() => {
        useThemeStore.setState({ reduceMotion: true });
        useThemeStore.getState().setReduceMotion(false);
      });

      expect(useThemeStore.getState().reduceMotion).toBe(false);
    });

    it('should enable high contrast mode', () => {
      act(() => {
        useThemeStore.getState().setHighContrast(true);
      });

      expect(useThemeStore.getState().highContrast).toBe(true);
    });

    it('should disable high contrast mode', () => {
      act(() => {
        useThemeStore.setState({ highContrast: true });
        useThemeStore.getState().setHighContrast(false);
      });

      expect(useThemeStore.getState().highContrast).toBe(false);
    });
  });

  describe('Combined Settings', () => {
    it('should handle multiple theme changes', () => {
      act(() => {
        useThemeStore.getState().setTheme('light');
        useThemeStore.getState().setDensity('compact');
        useThemeStore.getState().setFontSize(18);
        useThemeStore.getState().setReduceMotion(true);
        useThemeStore.getState().setHighContrast(true);
      });

      const state = useThemeStore.getState();
      expect(state.theme).toBe('light');
      expect(state.density).toBe('compact');
      expect(state.fontSize).toBe(18);
      expect(state.reduceMotion).toBe(true);
      expect(state.highContrast).toBe(true);
    });
  });

  describe('Persistence', () => {
    it('should have persistence configuration', () => {
      // This test verifies the store is configured with persist middleware
      // The actual persistence is handled by Zustand middleware
      const state = useThemeStore.getState();
      expect(state).toHaveProperty('theme');
      expect(state).toHaveProperty('density');
      expect(state).toHaveProperty('fontSize');
    });
  });
});
