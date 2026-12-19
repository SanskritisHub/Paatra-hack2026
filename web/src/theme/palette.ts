// The ONLY file in the app that contains hex colour values.
// Change a primitive here and every derived token (and the contrast check) follows.
// Keep this file free of imports and non-erasable TS syntax: scripts/check-contrast.ts
// runs it directly with `node --experimental-strip-types`.

export type Hex = `#${string}`
export type ThemeMode = 'light' | 'dark'

/** The user's palette (5 primitives) plus one colour reserved for destructive / error UI. */
export const palette = {
  olive: '#65763b',
  forest: '#24452b',
  sage: '#b9cca4',
  mist: '#dfe9ce',
  paper: '#f8f8f0',
  /** Destructive buttons and error text in light mode. */
  danger: '#9f1d1d',
  /** Error text in dark mode (danger is too dark to read on dark surfaces). */
  dangerLight: '#ffb4ab',
} as const satisfies Record<string, Hex>

const BLACK: Hex = '#000000'

function hexToRgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '')
  const full = h.length === 3 ? h.split('').map((c) => c + c).join('') : h
  const n = Number.parseInt(full, 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

function rgbToHex([r, g, b]: [number, number, number]): Hex {
  const to = (v: number) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, '0')
  return `#${to(r)}${to(g)}${to(b)}`
}

/**
 * Mix two colours in (gamma-encoded) sRGB, the same space browsers use for alpha compositing.
 * `amount` is the share of `b`: mix(a, b, 0) = a, mix(a, b, 1) = b.
 */
export function mix(a: string, b: string, amount: number): Hex {
  const ca = hexToRgb(a)
  const cb = hexToRgb(b)
  return rgbToHex([0, 1, 2].map((i) => ca[i] + (cb[i] - ca[i]) * amount) as [number, number, number])
}

/** WCAG 2.x relative luminance. */
export function luminance(hex: string): number {
  const lin = hexToRgb(hex).map((v) => {
    const c = v / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
}

/** WCAG 2.x contrast ratio (1–21). */
export function contrast(a: string, b: string): number {
  const la = luminance(a)
  const lb = luminance(b)
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

export const TOKEN_NAMES = [
  'background', 'foreground',
  'card', 'card-foreground',
  'popover', 'popover-foreground',
  'primary', 'primary-foreground',
  'secondary', 'secondary-foreground',
  'muted', 'muted-foreground',
  'accent', 'accent-foreground',
  'destructive', 'destructive-foreground',
  'border', 'input', 'ring', 'overlay',
  'bubble-bot', 'bubble-bot-foreground', 'bubble-bot-muted',
  'bubble-user', 'bubble-user-foreground', 'bubble-user-muted',
  'status-eligible-bg', 'status-eligible-fg',
  'status-check-bg', 'status-check-fg', 'status-check-border',
  'status-upcoming-bg', 'status-upcoming-fg',
  'danger-text',
] as const

export type TokenName = (typeof TOKEN_NAMES)[number]
export type TokenMap = Record<TokenName, Hex>

/** Semantic tokens per mode. Every value is a primitive or computed from primitives. */
export function getTokens(mode: ThemeMode, p: typeof palette = palette): TokenMap {
  const { olive, forest, sage, mist, paper, danger, dangerLight } = p
  /** 50/50 forest + olive: secondary text that still reads (≈5.7:1 on mist, 6.8:1 on paper). */
  const forestOlive = mix(forest, olive, 0.5)

  if (mode === 'light') {
    return {
      background: paper,
      foreground: forest,
      card: paper,
      'card-foreground': forest,
      popover: paper,
      'popover-foreground': forest,
      primary: forest,
      'primary-foreground': paper,
      secondary: sage,
      'secondary-foreground': forest,
      muted: mist,
      'muted-foreground': forestOlive,
      accent: mist,
      'accent-foreground': forest,
      destructive: danger,
      'destructive-foreground': paper,
      border: sage,
      input: olive,
      ring: forest,
      overlay: mix(forest, BLACK, 0.6),
      'bubble-bot': mist,
      'bubble-bot-foreground': forest,
      'bubble-bot-muted': forestOlive,
      'bubble-user': forest,
      'bubble-user-foreground': paper,
      'bubble-user-muted': sage,
      'status-eligible-bg': forest,
      'status-eligible-fg': paper,
      'status-check-bg': mist,
      'status-check-fg': forest,
      'status-check-border': olive,
      'status-upcoming-bg': sage,
      'status-upcoming-fg': forest,
      'danger-text': danger,
    }
  }

  /** Dark page: forest pulled ~45% toward black. */
  const night = mix(forest, BLACK, 0.45)
  /** Inset surfaces inside dark cards: between the page and the card. */
  const dusk = mix(forest, BLACK, 0.25)
  return {
    background: night,
    foreground: paper,
    card: forest,
    'card-foreground': paper,
    popover: forest,
    'popover-foreground': paper,
    primary: sage,
    'primary-foreground': forest,
    secondary: olive,
    'secondary-foreground': paper,
    muted: dusk,
    'muted-foreground': mist,
    accent: forestOlive,
    'accent-foreground': paper,
    destructive: danger,
    'destructive-foreground': paper,
    border: olive,
    input: sage,
    ring: mist,
    overlay: mix(forest, BLACK, 0.8),
    'bubble-bot': forest,
    'bubble-bot-foreground': paper,
    'bubble-bot-muted': mist,
    'bubble-user': sage,
    'bubble-user-foreground': forest,
    'bubble-user-muted': forest,
    'status-eligible-bg': sage,
    'status-eligible-fg': forest,
    'status-check-bg': night,
    'status-check-fg': mist,
    'status-check-border': sage,
    'status-upcoming-bg': olive,
    'status-upcoming-fg': paper,
    'danger-text': dangerLight,
  }
}
