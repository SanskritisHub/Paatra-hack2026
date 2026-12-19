import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Self-hosted fonts (no third-party CDN): Inter for English, Noto Sans Devanagari for Hindi.
import '@fontsource-variable/inter'
import '@fontsource-variable/noto-sans-devanagari'
import './index.css'
import { applyInitialPreferences } from './theme/apply'
import App from './App.tsx'

// Colours and text size before the first React render, so there is no flash.
applyInitialPreferences()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
