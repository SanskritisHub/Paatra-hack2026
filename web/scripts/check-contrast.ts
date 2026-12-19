// WCAG 2.x contrast check for every text/background and UI-boundary pair the app uses.
// Run: npm run check:contrast   (node --experimental-strip-types scripts/check-contrast.ts)
// Exits 1 if any text pair < 4.5:1, any UI boundary pair < 3:1, or a forbidden pair is used.

import { contrast, getTokens, mix, palette, type ThemeMode, type TokenMap, type TokenName } from '../src/theme/palette.ts'

type Kind = 'text' | 'ui'
interface Pair {
  kind: Kind
  fg: TokenName
  bg: TokenName
  where: string
  /** Optional: background is `bg` drawn at this alpha over `over` (hover states such as bg-primary/90). */
  alpha?: number
  over?: TokenName
}

const PAIRS: Pair[] = [
  // Body and surfaces
  { kind: 'text', fg: 'foreground', bg: 'background', where: 'body text' },
  { kind: 'text', fg: 'card-foreground', bg: 'card', where: 'card text' },
  { kind: 'text', fg: 'popover-foreground', bg: 'popover', where: 'toast / dialog text' },
  { kind: 'text', fg: 'foreground', bg: 'muted', where: 'text on inset panel' },
  { kind: 'text', fg: 'muted-foreground', bg: 'muted', where: 'secondary text on inset panel' },
  { kind: 'text', fg: 'muted-foreground', bg: 'background', where: 'secondary text on page' },
  { kind: 'text', fg: 'muted-foreground', bg: 'card', where: 'secondary text in card' },
  { kind: 'text', fg: 'primary', bg: 'background', where: 'links on page' },
  { kind: 'text', fg: 'primary', bg: 'card', where: 'links in card' },
  // Buttons
  { kind: 'text', fg: 'primary-foreground', bg: 'primary', where: 'primary button' },
  { kind: 'text', fg: 'primary-foreground', bg: 'primary', alpha: 0.9, over: 'background', where: 'primary button hover' },
  { kind: 'text', fg: 'secondary-foreground', bg: 'secondary', where: 'secondary button' },
  { kind: 'text', fg: 'secondary-foreground', bg: 'secondary', alpha: 0.8, over: 'background', where: 'secondary button hover' },
  { kind: 'text', fg: 'accent-foreground', bg: 'accent', where: 'hover / selected item' },
  { kind: 'text', fg: 'destructive-foreground', bg: 'destructive', where: 'delete button' },
  { kind: 'text', fg: 'destructive-foreground', bg: 'destructive', alpha: 0.9, over: 'background', where: 'delete button hover' },
  { kind: 'text', fg: 'danger-text', bg: 'background', where: 'error text on page' },
  { kind: 'text', fg: 'danger-text', bg: 'card', where: 'error text in card' },
  { kind: 'text', fg: 'danger-text', bg: 'muted', where: 'remove button hover' },
  { kind: 'text', fg: 'muted-foreground', bg: 'accent', where: 'secondary text on hovered item' },
  // Chat
  { kind: 'text', fg: 'bubble-bot-foreground', bg: 'bubble-bot', where: 'bot bubble (Hindi)' },
  { kind: 'text', fg: 'bubble-bot-muted', bg: 'bubble-bot', where: 'bot bubble (English)' },
  { kind: 'text', fg: 'bubble-user-foreground', bg: 'bubble-user', where: 'user bubble (Hindi)' },
  { kind: 'text', fg: 'bubble-user-muted', bg: 'bubble-user', where: 'user bubble (English)' },
  // Status badges (always icon + word as well)
  { kind: 'text', fg: 'status-eligible-fg', bg: 'status-eligible-bg', where: 'badge: appears eligible' },
  { kind: 'text', fg: 'status-check-fg', bg: 'status-check-bg', where: 'badge: check needed' },
  { kind: 'text', fg: 'status-upcoming-fg', bg: 'status-upcoming-bg', where: 'badge: upcoming' },
  // UI boundaries (WCAG 1.4.11, >= 3:1)
  { kind: 'ui', fg: 'input', bg: 'background', where: 'input / switch border on page' },
  { kind: 'ui', fg: 'input', bg: 'card', where: 'input border in card' },
  { kind: 'ui', fg: 'ring', bg: 'background', where: 'focus ring on page' },
  { kind: 'ui', fg: 'ring', bg: 'card', where: 'focus ring in card' },
  { kind: 'ui', fg: 'primary', bg: 'background', where: 'switch on / progress fill' },
]

// Never allowed as text on background, whatever token names they hide behind.
const P = palette
const FORBIDDEN: { fg: string; bg: string; label: string }[] = [
  { fg: P.olive, bg: P.sage, label: 'olive on sage (2.9:1)' },
  { fg: P.sage, bg: P.paper, label: 'sage text on paper (1.6:1)' },
  { fg: P.mist, bg: P.paper, label: 'mist text on paper (1.2:1)' },
  { fg: P.olive, bg: P.mist, label: 'olive body text on mist (4.0:1)' },
]

const MIN: Record<Kind, number> = { text: 4.5, ui: 3 }

function resolveBg(t: TokenMap, pair: Pair): string {
  if (pair.alpha === undefined || !pair.over) return t[pair.bg]
  // alpha over a backdrop == mix(backdrop, colour, alpha)
  return mix(t[pair.over], t[pair.bg], pair.alpha)
}

let failures = 0
const pad = (s: string, n: number) => (s.length >= n ? s : s + ' '.repeat(n - s.length))

for (const mode of ['light', 'dark'] as ThemeMode[]) {
  const t = getTokens(mode)
  console.log(`\n== ${mode.toUpperCase()} ==`)
  console.log(`${pad('kind', 5)} ${pad('foreground', 34)} ${pad('background', 40)} ${pad('ratio', 8)} ${pad('min', 4)} result  where`)
  for (const pair of PAIRS) {
    const fg = t[pair.fg]
    const bg = resolveBg(t, pair)
    const ratio = contrast(fg, bg)
    const min = MIN[pair.kind]
    const forbidden = pair.kind === 'text'
      ? FORBIDDEN.find((f) => f.fg === fg && f.bg === bg)
      : undefined
    const ok = ratio >= min && !forbidden
    if (!ok) failures++
    const bgLabel = pair.alpha !== undefined ? `${pair.bg}@${pair.alpha * 100}%/${pair.over}` : pair.bg
    console.log(
      `${pad(pair.kind, 5)} ${pad(`${pair.fg} ${fg}`, 34)} ${pad(`${bgLabel} ${bg}`, 40)} ${pad(ratio.toFixed(2), 8)} ${pad(String(min), 4)} ${ok ? 'PASS' : 'FAIL'}    ${pair.where}${forbidden ? `  [FORBIDDEN: ${forbidden.label}]` : ''}`,
    )
  }
}

console.log(failures === 0 ? '\nAll contrast checks passed.' : `\n${failures} contrast check(s) FAILED.`)
process.exit(failures === 0 ? 0 : 1)
