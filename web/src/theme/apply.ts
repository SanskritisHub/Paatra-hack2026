import { getTokens, TOKEN_NAMES, type ThemeMode } from './palette'

export const THEME_KEY = 'paatra-theme'
export const TEXT_SIZE_KEY = 'paatra-text-size'

/** Root font sizes for the A / A+ / A++ control. All rem-based sizes scale with it. */
export const TEXT_SIZES = [18, 20, 22] as const
export type TextSizeIndex = 0 | 1 | 2

function safeGet(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null // storage blocked (private mode, strict settings)
  }
}

function safeSet(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    /* ignore: preference just won't persist */
  }
}

export function getSavedMode(): ThemeMode | null {
  const v = safeGet(THEME_KEY)
  return v === 'light' || v === 'dark' ? v : null
}

export function getSystemMode(): ThemeMode {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function getInitialMode(): ThemeMode {
  return getSavedMode() ?? getSystemMode()
}

export function getInitialTextSize(): TextSizeIndex {
  const v = Number(safeGet(TEXT_SIZE_KEY))
  return v === 1 || v === 2 ? v : 0
}

/** Write every semantic token as a CSS variable on <html>, and flip the `dark` class. */
export function applyTheme(mode: ThemeMode) {
  const root = document.documentElement
  const tokens = getTokens(mode)
  for (const name of TOKEN_NAMES) root.style.setProperty(`--${name}`, tokens[name])
  root.classList.toggle('dark', mode === 'dark')
  root.style.colorScheme = mode
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', tokens.background)
  setFavicon(tokens.primary, tokens['primary-foreground'])
}

/** Favicon drawn from the palette, so no colour lives outside palette.ts. */
function setFavicon(bg: string, fg: string) {
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'><rect width='64' height='64' rx='14' fill='${bg}'/><text x='32' y='44' font-size='34' text-anchor='middle' font-family='sans-serif' font-weight='700' fill='${fg}'>प</text></svg>`
  let link = document.querySelector<HTMLLinkElement>('link[rel="icon"]')
  if (!link) {
    link = document.createElement('link')
    link.rel = 'icon'
    document.head.appendChild(link)
  }
  link.type = 'image/svg+xml'
  link.href = `data:image/svg+xml,${encodeURIComponent(svg)}`
}

export function saveMode(mode: ThemeMode) {
  safeSet(THEME_KEY, mode)
}

export function applyTextSize(index: TextSizeIndex) {
  document.documentElement.style.fontSize = `${TEXT_SIZES[index]}px`
}

export function saveTextSize(index: TextSizeIndex) {
  safeSet(TEXT_SIZE_KEY, String(index))
}

/** Call once before React renders, so the first paint already has the right colours and size. */
export function applyInitialPreferences() {
  applyTheme(getInitialMode())
  applyTextSize(getInitialTextSize())
}
