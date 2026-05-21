import type { Config } from 'tailwindcss';

/** @type {import('tailwindcss').Config} */
const config: Config = {
  darkMode: ["class"],
  content: [
    './pages/**/*.{ts,tsx}',
    './components/**/*.{ts,tsx}',
    './app/**/*.{ts,tsx}',
    './src/**/*.{ts,tsx}',
  ],
  safelist: [
    // MultiView grid layouts (dynamic getGridClasses())
    'grid-cols-1', 'grid-cols-2', 'grid-rows-2', 'grid-rows-3', 'grid-rows-4',
    // bot/page.tsx statusColor() (dynamic function return)
    'bg-green-500', 'bg-red-500', 'bg-yellow-500', 'bg-orange-500',
    // journal/page.tsx typeColor() (dynamic function return)
    'bg-blue-500/10', 'text-blue-600', 'border-blue-200',
    'bg-green-500/10', 'text-green-600', 'border-green-200',
    'bg-yellow-500/10', 'text-yellow-600', 'border-yellow-200',
    'bg-purple-500/10', 'text-purple-600', 'border-purple-200',
    'bg-cyan-500/10', 'text-cyan-600', 'border-cyan-200',
    // CrawlerStatus.tsx (ternary chains -- defensive safelist)
    'bg-blue-100', 'bg-green-100', 'bg-red-100', 'bg-gray-100',
    'text-blue-600', 'text-green-600', 'text-red-600', 'text-gray-600',
  ],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: {
        "2xl": "1400px",
      },
    },
    extend: {
      colors: {
        // Financial Trading Colors
        'up': {
          DEFAULT: '#ef4444', // Red for Korean market (price increase)
          light: '#fca5a5',
          dark: '#b91c1c',
        },
        'down': {
          DEFAULT: '#3b82f6', // Blue for Korean market (price decrease)
          light: '#93c5fd',
          dark: '#1e40af',
        },
        'neutral-price': '#6b7280',
        
        // Background Depth System (for layered UI)
        'depth-1': 'hsl(var(--depth-1))', // Base layer
        'depth-2': 'hsl(var(--depth-2))', // Elevated cards
        'depth-3': 'hsl(var(--depth-3))', // Modals, popovers
        
        // Standard shadcn/ui colors
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        popover: {
          DEFAULT: "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
      },
      // Tabular Nums for financial data (fixed-width numbers)
      fontFamily: {
        mono: [
          'var(--font-mono)',
          'ui-monospace',
          'SFMono-Regular',
          'Menlo',
          'Monaco',
          'Consolas',
          'Liberation Mono',
          'Courier New',
          'monospace',
        ],
      },
      // Numeric font feature for aligned numbers
      fontFeatureSettings: {
        'numeric': '"tnum"', // Tabular numerals
      },
      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      keyframes: {
        "accordion-down": {
          from: { height: '0' },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: '0' },
        },
        // Flash animation for real-time price updates
        "flash-up": {
          '0%, 100%': { backgroundColor: 'transparent' },
          '50%': { backgroundColor: 'rgba(239, 68, 68, 0.2)' },
        },
        "flash-down": {
          '0%, 100%': { backgroundColor: 'transparent' },
          '50%': { backgroundColor: 'rgba(59, 130, 246, 0.2)' },
        },
        // Pulse animations for P&L changes
        "pulse-green": {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.8', transform: 'scale(1.02)' },
        },
        "pulse-red": {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.8', transform: 'scale(1.02)' },
        },
        // Fade animations
        "fade-in": {
          '0%': { opacity: '0', transform: 'translateY(-10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        "fade-out": {
          '0%': { opacity: '0.3' },
          '100%': { opacity: '0' },
        },
        // Slide animations for toast
        "slide-in-right": {
          '0%': { opacity: '0', transform: 'translateX(100%)' },
          '100%': { opacity: '1', transform: 'translateX(0)' },
        },
        "slide-out-right": {
          '0%': { opacity: '1', transform: 'translateX(0)' },
          '100%': { opacity: '0', transform: 'translateX(100%)' },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
        "flash-up": "flash-up 0.5s ease-in-out",
        "flash-down": "flash-down 0.5s ease-in-out",
        "pulse-green": "pulse-green 0.6s ease-in-out",
        "pulse-red": "pulse-red 0.6s ease-in-out",
        "fade-in": "fade-in 0.3s ease-out",
        "fade-out": "fade-out 0.5s ease-out forwards",
        "slide-in-right": "slide-in-right 0.3s ease-out",
        "slide-out-right": "slide-out-right 0.3s ease-out forwards",
      },
    },
  },
  plugins: [],
};

export default config;
