import { CircleCheck, CircleHelp, CircleX } from 'lucide-react'
import type { ResultStatus } from '@/lib/api-types'
import { cn } from '@/lib/utils'

const STATUS: Record<ResultStatus, { Icon: typeof CircleCheck; hi: string; en: string; cls: string }> = {
  eligible: {
    Icon: CircleCheck,
    hi: 'पात्र लगते हैं',
    en: 'Appears eligible',
    cls: 'border-status-eligible-bg bg-status-eligible-bg text-status-eligible-fg',
  },
  undecided: {
    Icon: CircleHelp,
    hi: 'जाँच ज़रूरी',
    en: 'Check needed',
    cls: 'border-status-check-border bg-status-check-bg text-status-check-fg',
  },
  not_eligible: {
    Icon: CircleX,
    hi: 'पात्र नहीं',
    en: 'Not eligible',
    cls: 'border-input bg-background text-foreground',
  },
}

/** Status is always icon + word, never colour alone. */
export function StatusBadge({ status, className }: { status: ResultStatus; className?: string }) {
  const s = STATUS[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-sm font-semibold whitespace-nowrap',
        s.cls,
        className,
      )}
    >
      <s.Icon aria-hidden="true" className="size-4 shrink-0" />
      <span>
        {s.hi} · <span lang="en">{s.en}</span>
      </span>
    </span>
  )
}
