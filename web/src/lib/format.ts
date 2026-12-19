const inr = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
})
const inrWhole = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const num = new Intl.NumberFormat('en-IN')

/** ₹ with 2–4 decimals, for per-call costs (₹0.0021, ₹0.17). */
export const formatCost = (v: number) => inr.format(v)
/** ₹ without decimals, Indian grouping (₹1,20,000). */
export const formatRupees = (v: number) => inrWhole.format(v)
export const formatNumber = (v: number) => num.format(v)

/** HH:MM:SS in local time. */
export function formatTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleTimeString('en-GB', { hour12: false })
}

/** 2026-12-18 -> 18 Dec 2026 (kept as-is if unparseable). */
export function formatDate(ymd: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(ymd)
  if (!m) return ymd
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])))
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
}
