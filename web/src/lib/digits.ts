/** Convert Devanagari digits (०-९) to ASCII and drop anything that is not a digit, comma or dot. */
export function normalizeDigits(input: string, allowDecimal = true): string {
  const ascii = input.replace(/[०-९]/g, (d) => String(d.charCodeAt(0) - 0x0966))
  const cleaned = ascii.replace(allowDecimal ? /[^\d.,]/g : /[^\d]/g, '')
  if (!allowDecimal) return cleaned
  // keep only the first dot
  const i = cleaned.indexOf('.')
  return i === -1 ? cleaned : cleaned.slice(0, i + 1) + cleaned.slice(i + 1).replace(/\./g, '')
}

export function parseNumber(raw: string): number | null {
  const t = raw.replace(/,/g, '').trim()
  if (!t || t === '.') return null
  const n = Number(t)
  return Number.isFinite(n) ? n : null
}
