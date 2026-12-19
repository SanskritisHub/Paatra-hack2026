import type { ReactNode } from 'react'
import { cn } from '@/lib/utils'

interface BiProps {
  hi: ReactNode
  en?: ReactNode | null
  className?: string
  enClassName?: string
  /** inline: "हाँ · Yes"   stacked: Hindi on top, English underneath. */
  layout?: 'inline' | 'stacked'
}

/** Hindi first, English second. English is marked lang="en" so screen readers switch voice. */
export function Bi({ hi, en, className, enClassName, layout = 'inline' }: BiProps) {
  if (layout === 'stacked') {
    return (
      <span className={cn('flex flex-col', className)}>
        <span>{hi}</span>
        {en ? (
          <span lang="en" className={cn('text-sm font-normal', enClassName)}>
            {en}
          </span>
        ) : null}
      </span>
    )
  }
  return (
    <span className={className}>
      {hi}
      {en ? (
        <>
          <span aria-hidden="true"> · </span>
          <span lang="en" className={enClassName}>
            {en}
          </span>
        </>
      ) : null}
    </span>
  )
}
