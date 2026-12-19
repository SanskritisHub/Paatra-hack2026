import { Check } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Bi } from '@/components/bi'
import type { ChoiceOption } from '@/lib/api-types'
import { cn } from '@/lib/utils'

interface Props {
  options: ChoiceOption[]
  onChoose: (value: string) => void
  disabled?: boolean
  /** Consent: first option is the primary action. */
  emphasizeFirst?: boolean
  /** Value currently being sent (shows a check so the tap feels acknowledged). */
  chosen?: string | null
  /** Value filled in from a spoken answer, not yet sent: highlighted so the person can check it. */
  proposed?: string | null
}

export function ChoiceButtons({ options, onChoose, disabled, emphasizeFirst, chosen, proposed }: Props) {
  const cols = options.length === 3 ? 'sm:grid-cols-3' : options.length === 1 ? '' : 'sm:grid-cols-2'
  return (
    <div className={cn('grid grid-cols-1 gap-3', cols)}>
      {options.map((o, i) => (
        <Button
          key={o.value}
          type="button"
          size="lg"
          variant={(emphasizeFirst && i === 0 && !proposed) || proposed === o.value ? 'default' : 'outline'}
          disabled={disabled}
          onClick={() => onChoose(o.value)}
          aria-describedby={proposed === o.value ? 'heard-from-voice' : undefined}
          className={cn(
            'h-auto min-h-14 justify-start gap-3 py-3 text-left whitespace-normal',
            proposed === o.value && 'ring-4 ring-ring/50',
          )}
        >
          {(chosen === o.value || proposed === o.value) && <Check aria-hidden="true" className="size-5 shrink-0" />}
          <Bi layout="stacked" hi={o.label_hi} en={o.label_en} className="text-lg font-semibold" />
        </Button>
      ))}
      {proposed && (
        <span id="heard-from-voice" className="sr-only">
          आवाज़ से भरा गया · Filled in from your voice
        </span>
      )}
    </div>
  )
}
