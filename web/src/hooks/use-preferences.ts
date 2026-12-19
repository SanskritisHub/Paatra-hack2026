import { useCallback, useEffect, useState } from 'react'
import {
  applyTextSize,
  applyTheme,
  getInitialMode,
  getInitialTextSize,
  getSavedMode,
  saveMode,
  saveTextSize,
  type TextSizeIndex,
} from '@/theme/apply'
import type { ThemeMode } from '@/theme/palette'

const DEBUG_KEY = 'paatra-debug-panel'
const READ_ALOUD_KEY = 'paatra-read-aloud'

/** Display preferences only (no personal data): theme, text size, read aloud, behind-the-scenes panel. */
export function usePreferences() {
  const [mode, setModeState] = useState<ThemeMode>(getInitialMode)
  const [textSize, setTextSizeState] = useState<TextSizeIndex>(getInitialTextSize)
  const [showDebug, setShowDebugState] = useState<boolean>(() => {
    try {
      return window.sessionStorage.getItem(DEBUG_KEY) === '1'
    } catch {
      return false
    }
  })

  // Read each new question aloud. On unless turned off: many users find reading hard.
  const [readAloud, setReadAloudState] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(READ_ALOUD_KEY) !== '0'
    } catch {
      return true
    }
  })

  useEffect(() => applyTheme(mode), [mode])
  useEffect(() => applyTextSize(textSize), [textSize])

  // Follow the OS theme until the user picks one explicitly.
  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = () => {
      if (!getSavedMode()) setModeState(mq.matches ? 'dark' : 'light')
    }
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  const setMode = useCallback((m: ThemeMode) => {
    saveMode(m)
    setModeState(m)
  }, [])

  const setTextSize = useCallback((s: TextSizeIndex) => {
    saveTextSize(s)
    setTextSizeState(s)
  }, [])

  const setShowDebug = useCallback((v: boolean) => {
    try {
      window.sessionStorage.setItem(DEBUG_KEY, v ? '1' : '0')
    } catch {
      /* ignore */
    }
    setShowDebugState(v)
  }, [])

  const setReadAloud = useCallback((v: boolean) => {
    try {
      window.localStorage.setItem(READ_ALOUD_KEY, v ? '1' : '0')
    } catch {
      /* ignore */
    }
    setReadAloudState(v)
  }, [])

  return { mode, setMode, textSize, setTextSize, showDebug, setShowDebug, readAloud, setReadAloud }
}
