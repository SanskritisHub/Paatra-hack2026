import { useId, useState } from 'react'
import { CircleAlert, Minus, Plus, SendHorizontal } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { InputSpec } from '@/lib/api-types'
import { normalizeDigits, parseNumber } from '@/lib/digits'
import { formatNumber } from '@/lib/format'
import { Bi } from '@/components/bi'
import { MicButton } from './mic-button'

type NumberSpec = Extract<InputSpec, { kind: 'number' }>

interface Props {
  spec: NumberSpec
  onSubmit: (value: number) => void
  onVoice: (audio: Blob, filename: string) => void
  voiceDisabled?: boolean
}

/** Stepper size that makes sense for the range (age: 1, income: 1,000). */
function stepFor(min: number, max: number): number {
  const range = Math.abs(max - min)
  if (range <= 200) return 1
  if (range <= 2_000) return 10
  if (range <= 20_000) return 100
  if (range <= 200_000) return 1_000
  return 5_000
}

export function NumberAnswer({ spec, onSubmit, onVoice, voiceDisabled }: Props) {
  const [raw, setRaw] = useState('')
  const [error, setError] = useState<{ hi: string; en: string } | null>(null)
  const id = useId()
  const step = stepFor(spec.min, spec.max)
  const value = parseNumber(raw)

  function validate(v: number | null) {
    if (v === null) return { hi: 'कृपया एक संख्या लिखें', en: 'Please enter a number' }
    if (v < spec.min) return { hi: `कम से कम ${formatNumber(spec.min)}`, en: `Must be at least ${formatNumber(spec.min)}` }
    if (v > spec.max) return { hi: `ज़्यादा से ज़्यादा ${formatNumber(spec.max)}`, en: `Must be at most ${formatNumber(spec.max)}` }
    return null
  }

  function bump(dir: 1 | -1) {
    setRaw((prev) => {
      const current = parseNumber(prev)
      const base = current ?? (dir > 0 ? spec.min - step : spec.min)
      return String(Math.min(spec.max, Math.max(spec.min, base + dir * step)))
    })
    setError(null)
  }

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const err = validate(value)
    setError(err)
    if (!err && value !== null) onSubmit(value)
  }

  const describedBy = [`${id}-hint`, error ? `${id}-err` : null].filter(Boolean).join(' ')

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-3">
      <label htmlFor={id} className="text-base font-medium">
        आपका जवाब ({spec.unit_hi}) · <span lang="en">Your answer ({spec.unit_en})</span>
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="outline"
          size="icon-lg"
          onClick={() => bump(-1)}
          aria-label={`${formatNumber(step)} घटाएँ · Decrease by ${formatNumber(step)}`}
        >
          <Minus aria-hidden="true" className="size-5" />
        </Button>
        <Input
          id={id}
          inputMode="decimal"
          autoComplete="off"
          value={raw}
          onChange={(e) => {
            setRaw(normalizeDigits(e.target.value))
            if (error) setError(null)
          }}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className="h-14 w-44 text-center text-2xl font-semibold tabular-nums"
        />
        <Button
          type="button"
          variant="outline"
          size="icon-lg"
          onClick={() => bump(1)}
          aria-label={`${formatNumber(step)} बढ़ाएँ · Increase by ${formatNumber(step)}`}
        >
          <Plus aria-hidden="true" className="size-5" />
        </Button>
        <span className="text-base">
          {spec.unit_hi} <span lang="en" className="text-sm text-muted-foreground">({spec.unit_en})</span>
        </span>
      </div>

      <p id={`${id}-hint`} className="text-sm text-muted-foreground">
        {value !== null && value >= 1000 ? (
          <span className="mr-2 font-semibold text-foreground tabular-nums">= {formatNumber(value)}</span>
        ) : null}
        सीमा {formatNumber(spec.min)} से {formatNumber(spec.max)} ·{' '}
        <span lang="en">
          range {formatNumber(spec.min)}–{formatNumber(spec.max)}
        </span>
      </p>

      {error && (
        <p id={`${id}-err`} className="flex items-center gap-2 text-sm font-medium text-danger-text">
          <CircleAlert aria-hidden="true" className="size-4 shrink-0" />
          <span>
            {error.hi} · <span lang="en">{error.en}</span>
          </span>
        </p>
      )}

      <div className="flex flex-wrap items-start gap-4">
        <Button type="submit" size="lg" className="gap-2">
          <SendHorizontal aria-hidden="true" className="size-5" />
          <Bi hi="भेजें" en="Send" />
        </Button>
        {spec.allow_voice && <MicButton onVoice={onVoice} disabled={voiceDisabled} />}
      </div>
    </form>
  )
}
