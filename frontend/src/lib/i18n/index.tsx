'use client'

import {
  createContext,
  useContext,
  useState,
  useCallback,
  useEffect,
  type ReactNode,
} from 'react'
import ko, { type TranslationKeys } from './locales/ko'
import en from './locales/en'

// -- Types --

export type Locale = 'ko' | 'en'

type FlattenKeys<T, P extends string = ''> = T extends string
  ? P
  : {
      [K in keyof T & string]: FlattenKeys<T[K], P extends '' ? K : `${P}.${K}`>
    }[keyof T & string]

export type TranslationKey = FlattenKeys<TranslationKeys>

// -- Locales Map --

const locales: Record<Locale, TranslationKeys> = { ko, en }

// -- Helper: resolve dotted key --

function resolve(obj: TranslationKeys, key: string): string {
  if (!key) return ''
  const parts = key.split('.')
  let current: unknown = obj
  for (const part of parts) {
    if (current === null || current === undefined || typeof current !== 'object') return key
    current = (current as Record<string, unknown>)[part]
  }
  return typeof current === 'string' ? current : key
}

// -- Context --

interface I18nContextValue {
  locale: Locale
  setLocale: (locale: Locale) => void
  t: (key: TranslationKey) => string
}

const I18nContext = createContext<I18nContextValue | null>(null)

// -- Storage key --

const LOCALE_STORAGE_KEY = 'tradepro-locale'

// -- Provider --

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>('ko')

  // Hydrate from localStorage on mount
  useEffect(() => {
    try {
      const stored = localStorage.getItem(LOCALE_STORAGE_KEY)
      if (stored === 'en' || stored === 'ko') {
        setLocaleState(stored)
      }
    } catch {
      // SSR or no localStorage -- keep default
    }
  }, [])

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next)
    try {
      localStorage.setItem(LOCALE_STORAGE_KEY, next)
    } catch {
      // Ignore storage errors
    }
    // Update <html lang="..."> attribute
    if (typeof document !== 'undefined') {
      document.documentElement.lang = next
    }
  }, [])

  const t = useCallback(
    (key: TranslationKey): string => resolve(locales[locale], key),
    [locale],
  )

  return (
    <I18nContext.Provider value={{ locale, setLocale, t }}>
      {children}
    </I18nContext.Provider>
  )
}

// -- Hook --

export function useI18n() {
  const ctx = useContext(I18nContext)
  if (!ctx) {
    throw new Error('useI18n must be used within <I18nProvider>')
  }
  return ctx
}

// Re-export types
export type { TranslationKeys }
