/**
 * Density Provider - UI Density Mode (Compact/Comfortable/Spacious)
 * 
 * Allows users to switch between different UI density modes
 */

'use client'

import React, { createContext, useContext, useState, useEffect } from 'react'

type DensityMode = 'compact' | 'comfortable' | 'spacious'

interface DensityContextValue {
  mode: DensityMode
  setMode: (mode: DensityMode) => void
  toggleMode: () => void
}

const DensityContext = createContext<DensityContextValue | undefined>(undefined)

export function DensityProvider({
  children,
  defaultMode = 'comfortable'
}: {
  children: React.ReactNode
  defaultMode?: DensityMode
}) {
  const [mode, setModeState] = useState<DensityMode>(defaultMode)

  // Load saved mode from localStorage
  useEffect(() => {
    try {
      const saved = localStorage.getItem('density-mode') as DensityMode
      if (saved && ['compact', 'comfortable', 'spacious'].includes(saved)) {
        setModeState(saved)
      }
    } catch {
      // localStorage may be blocked (e.g. private browsing, SecurityError)
    }
  }, [])

  const setMode = (newMode: DensityMode) => {
    setModeState(newMode)
    try {
      localStorage.setItem('density-mode', newMode)
    } catch {
      // localStorage may be blocked
    }
    
    // Apply CSS class to body
    document.body.classList.remove('density-compact', 'density-comfortable', 'density-spacious')
    document.body.classList.add(`density-${newMode}`)
  }

  const toggleMode = () => {
    const modes: DensityMode[] = ['compact', 'comfortable', 'spacious']
    const currentIndex = modes.indexOf(mode)
    const nextMode = modes[(currentIndex + 1) % modes.length]
    setMode(nextMode)
  }

  // Apply density class whenever mode changes
  useEffect(() => {
    document.body.classList.add(`density-${mode}`)
    return () => {
      document.body.classList.remove(`density-${mode}`)
    }
  }, [mode])

  return (
    <DensityContext.Provider value={{ mode, setMode, toggleMode }}>
      {children}
    </DensityContext.Provider>
  )
}

export function useDensity() {
  const context = useContext(DensityContext)
  if (!context) {
    throw new Error('useDensity must be used within DensityProvider')
  }
  return context
}
