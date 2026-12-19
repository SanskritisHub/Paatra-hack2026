import { forwardRef, useState } from 'react'
import { CalendarClock, ChevronDown, Info } from 'lucide-react'
import { m, type Variants } from 'motion/react'
import { Button } from '@/components/ui/button'
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible'
import { Bi } from '@/components/bi'
import { ListenButton } from '@/components/chat/listen-button'
import type { ResultItem, Results } from '@/lib/api-types'
import { bubbleSpring, CARD_STAGGER } from '@/lib/motion'
import { SchemeCard } from './scheme-card'

const listVariants: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: CARD_STAGGER } },
}
const itemVariants: Variants = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: bubbleSpring },
}

function CardList({ items, label }: { items: ResultItem[]; label: string }) {
  return (
    <m.ol aria-label={label} variants={listVariants} initial="hidden" animate="show" className="flex flex-col gap-4">
      {items.map((item) => (
        <m.li key={`${item.scheme_id}-${item.member?.id ?? 'family'}`} variants={itemVariants}>
          <SchemeCard item={item} />
        </m.li>
      ))}
    </m.ol>
  )
}

export const ResultsView = forwardRef<HTMLHeadingElement, { results: Results }>(function ResultsView({ results }, headingRef) {
  const [othersOpen, setOthersOpen] = useState(false)

  return (
    <section aria-labelledby="results-heading" className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <h2
          id="results-heading"
          ref={headingRef}
          tabIndex={-1}
          className="scroll-mt-[calc(var(--header-h,4rem)+1rem)] rounded-md text-2xl font-bold"
        >
          आपके परिवार के लिए मुख्य योजनाएँ
          <span lang="en" className="block text-base font-medium text-muted-foreground">
            Top schemes for your family
          </span>
        </h2>
        {results.summary_audio_url && (
          <ListenButton
            id="results-summary"
            url={results.summary_audio_url}
            label={{ hi: 'सारांश सुनें', en: 'Listen to summary' }}
            size="default"
            className="self-start"
          />
        )}
      </div>

      <CardList items={results.top} label="मुख्य योजनाएँ · Top schemes" />

      {results.others.length > 0 && (
        <Collapsible open={othersOpen} onOpenChange={setOthersOpen}>
          <CollapsibleTrigger asChild>
            <Button variant="outline" size="lg" className="group w-full justify-between">
              <span>
                और योजनाएँ · <span lang="en">More schemes ({results.others.length})</span>
              </span>
              <ChevronDown
                aria-hidden="true"
                className="size-5 transition-transform duration-200 group-data-[state=open]:rotate-180"
              />
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent className="pt-4">
            {othersOpen && <CardList items={results.others} label="और योजनाएँ · More schemes" />}
          </CollapsibleContent>
        </Collapsible>
      )}

      {results.upcoming.length > 0 && (
        <section aria-labelledby="upcoming-heading" className="flex flex-col gap-3">
          <h3 id="upcoming-heading" className="text-xl font-bold">
            आने वाली पात्रता · <span lang="en">Upcoming</span>
          </h3>
          <ul className="flex flex-col gap-3">
            {results.upcoming.map((u) => (
              <li
                key={`${u.scheme_id}-${u.member.id}`}
                className="flex flex-col gap-2 rounded-xl border border-border bg-card p-4 text-card-foreground sm:flex-row sm:items-start"
              >
                <span className="inline-flex items-center gap-1.5 self-start rounded-full bg-status-upcoming-bg px-3 py-0.5 text-sm font-semibold whitespace-nowrap text-status-upcoming-fg">
                  <CalendarClock aria-hidden="true" className="size-4" />
                  <Bi hi={`${u.years} साल बाद`} en={`in ${u.years} years`} />
                </span>
                <div className="min-w-0">
                  <p className="font-semibold">
                    {u.name_hi}{' '}
                    <span lang="en" className="text-sm font-normal text-muted-foreground">
                      ({u.name_en})
                    </span>
                  </p>
                  <p>
                    {u.member.relation_hi}, अभी {u.member.age} साल: {u.condition_hi}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {results.not_eligible_count > 0 && (
        <p className="text-sm text-muted-foreground">
          {results.not_eligible_count} और योजनाओं की शर्तें अभी पूरी नहीं होतीं ·{' '}
          <span lang="en">{results.not_eligible_count} other schemes don’t apply right now</span>
        </p>
      )}

      <aside aria-label="ज़रूरी सूचना · Disclaimer" className="flex gap-3 rounded-xl border border-border bg-muted p-4 text-foreground">
        <Info aria-hidden="true" className="mt-1 size-5 shrink-0" />
        <div className="flex flex-col gap-1">
          <p>{results.disclaimer_hi}</p>
          <p lang="en" className="text-sm text-muted-foreground">
            {results.disclaimer_en}
          </p>
          <p className="text-xs text-muted-foreground">
            <span lang="en">Rules version </span>
            <span className="font-mono">{results.rules_version}</span>
          </p>
        </div>
      </aside>
    </section>
  )
})
