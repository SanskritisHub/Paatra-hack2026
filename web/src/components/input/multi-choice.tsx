import { useState } from 'react'
import { Check, SendHorizontal } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Bi } from '@/components/bi'
import type { ChoiceOption } from '@/lib/api-types'
import { cn } from '@/lib/utils'

interface Props {
  /** People to pick (one or more). */
  options: ChoiceOption[]
  /** Answers that stand alone, e.g. "पता नहीं · Don't know": sent at once, clearing any picks. */
  exclusive: ChoiceOption[]
  /** Sends the picked values joined by commas ("m2,m5"), or one exclusive value. */
  onSend: (value: string) => void
  disabled?: boolean
  /** People filled in from a spoken answer (remount with a new key to apply a new one). */
  initial?: string[]
}

/** "Who-all" question: toggle each person, then send once. */
export function MultiChoice({ options, exclusive, onSend, disabled, initial }: Props) {
  const [picked, setPicked] = useState<string[]>(() => (initial ?? []).filter((v) => options.some((o) => o.value === v)))
  const toggle = (v: string) => setPicked((p) => (p.includes(v) ? p.filter((x) => x !== v) : [...p, v]))
  const cols = options.length === 1 ? '' : 'sm:grid-cols-2'

  return (
    <div className="flex flex-col gap-4">
      <div role="group" aria-label="एक या ज़्यादा चुनें · Choose one or more" className={cn('grid grid-cols-1 gap-3', cols)}>
        {options.map((o) => {
          const on = picked.includes(o.value)
          return (
            <Button
              key={o.value}
              type="button"
              size="lg"
              variant={on ? 'default' : 'outline'}
              aria-pressed={on}
              disabled={disabled}
              onClick={() => toggle(o.value)}
              className="h-auto min-h-14 justify-start gap-3 py-3 text-left whitespace-normal"
            >
              <span
                aria-hidden="true"
                className={cn(
                  'grid size-6 shrink-0 place-items-center rounded-md border-2',
                  on ? 'border-primary-foreground' : 'border-current',
                )}
              >
                {on && <Check className="size-4" />}
              </span>
              <Bi layout="stacked" hi={o.label_hi} en={o.label_en} className="text-lg font-semibold" />
            </Button>
          )
        })}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" size="lg" disabled={disabled || picked.length === 0} onClick={() => onSend(picked.join(','))}>
          <SendHorizontal aria-hidden="true" className="size-5" />
          <Bi hi="भेजें" en={`Send (${picked.length})`} />
        </Button>
        {exclusive.map((o) => (
          <Button key={o.value} type="button" size="lg" variant="outline" disabled={disabled} onClick={() => onSend(o.value)}>
            <Bi hi={o.label_hi} en={o.label_en} />
          </Button>
        ))}
      </div>
    </div>
  )
}
