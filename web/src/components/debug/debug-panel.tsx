import type { ReactNode } from 'react'
import { Check } from 'lucide-react'
import type { DebugInfo } from '@/lib/api-types'
import { formatCost, formatTime } from '@/lib/format'
import { cn } from '@/lib/utils'

interface Props {
  debug: DebugInfo | null
  lastRequestId: string | null
  mock: boolean
}

function Section({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2 rounded-xl border border-border bg-card p-4 text-card-foreground">
      <h3 className="text-base font-semibold">{title}</h3>
      {children}
    </section>
  )
}

/** Horizontal-scroll wrapper that keyboard users can scroll too. */
function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className="-mx-1 overflow-x-auto rounded-md px-1">
      {children}
    </div>
  )
}

const th = 'px-2 py-1.5 text-left text-xs font-semibold whitespace-nowrap text-muted-foreground'
const td = 'px-2 py-1.5 align-top whitespace-nowrap'

export function DebugPanel({ debug, lastRequestId, mock }: Props) {
  const turns = debug ? [...debug.turns].reverse() : []
  // Group steps by request (newest request first) so the table stays narrow enough for a side panel.
  const groups: { requestId: string; at: string; cost: number; turns: typeof turns }[] = []
  for (const t of turns) {
    let g = groups.find((x) => x.requestId === t.request_id)
    if (!g) {
      g = { requestId: t.request_id, at: t.at, cost: 0, turns: [] }
      groups.push(g)
    }
    g.cost += t.cost_inr
    g.turns.unshift(t) // chronological inside a request
    if (t.at < g.at) g.at = t.at
  }
  const requests = groups.length
  const planner = debug?.planner ?? null

  return (
    <div className="flex flex-col gap-4 text-sm">
      <div>
        <p className="text-muted-foreground">
          अगला सवाल कैसे चुना गया और हर कदम का ख़र्च ·{' '}
          <span lang="en">How the next question was chosen, and what each step cost.</span>
        </p>
        {mock && (
          <p lang="en" className="mt-1 font-medium">
            Mock mode: costs and timings are illustrative.
          </p>
        )}
      </div>

      <Section title={<>सत्र का कुल ख़र्च · <span lang="en">Session cost</span></>}>
        <p className="text-3xl font-bold tabular-nums">{formatCost(debug?.session_cost_inr ?? 0)}</p>
        <p lang="en" className="text-muted-foreground">
          {turns.length} steps across {requests} requests
        </p>
        {lastRequestId && (
          <p lang="en" className="break-all">
            Last request: <span className="font-mono text-xs select-all">{lastRequestId}</span>
          </p>
        )}
      </Section>

      <Section title={<>अगला सवाल क्यों · <span lang="en">Why this question</span></>}>
        {planner ? (
          <>
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
              <dt lang="en" className="font-semibold">Fact</dt>
              <dd className="font-mono text-xs leading-[1.6] break-all">{planner.fact ?? '— (none, showing results)'}</dd>
              <dt lang="en" className="font-semibold">Reason</dt>
              <dd lang="en">{planner.reason}</dd>
            </dl>
            {planner.candidates.length > 0 && (
              <TableScroll label="Candidate facts and scores">
                <table className="w-full border-collapse">
                  <caption lang="en" className="sr-only">Candidate facts and their scores</caption>
                  <thead>
                    <tr className="border-b border-border">
                      <th scope="col" lang="en" className={th}>Candidate fact</th>
                      <th scope="col" lang="en" className={cn(th, 'text-right')}>Score</th>
                      <th scope="col" className={th}><span className="sr-only">Chosen</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {planner.candidates.map((c) => {
                      const chosen = c.fact === planner.fact
                      return (
                        <tr key={c.fact} className={cn('border-b border-border last:border-0', chosen && 'font-semibold')}>
                          <td className={cn(td, 'font-mono text-xs')}>{c.fact}</td>
                          <td className={cn(td, 'text-right tabular-nums')}>{c.score.toFixed(2)}</td>
                          <td className={td}>
                            {chosen && (
                              <span className="inline-flex items-center gap-1">
                                <Check aria-hidden="true" className="size-4" />
                                <span lang="en">chosen</span>
                              </span>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </TableScroll>
            )}
          </>
        ) : (
          <p lang="en" className="text-muted-foreground">
            No planner decision yet.
          </p>
        )}
      </Section>

      <Section title={<>हर कदम · <span lang="en">Every step (newest request first)</span></>}>
        {turns.length === 0 ? (
          <p lang="en" className="text-muted-foreground">
            Nothing yet.
          </p>
        ) : (
          <TableScroll label="Request log">
            <table className="w-full border-collapse" lang="en">
              <caption className="sr-only">Every backend step, grouped by request: stage, vendor, duration and cost</caption>
              <thead>
                <tr className="border-b border-border">
                  <th scope="col" className={th}>Stage</th>
                  <th scope="col" className={th}>Vendor</th>
                  <th scope="col" className={cn(th, 'text-right')}>ms</th>
                  <th scope="col" className={cn(th, 'text-right')}>₹</th>
                </tr>
              </thead>
              {groups.map((g) => (
                <tbody key={g.requestId} className="border-b-2 border-border last:border-0">
                  <tr>
                    <th scope="rowgroup" colSpan={3} className="px-2 pt-2.5 pb-1 text-left font-normal">
                      <span className="tabular-nums">{formatTime(g.at)}</span>{' '}
                      <span className="font-mono text-xs select-all">{g.requestId}</span>
                    </th>
                    <td className={cn(td, 'pt-2.5 pb-1 text-right font-semibold tabular-nums')}>{formatCost(g.cost)}</td>
                  </tr>
                  {g.turns.map((t, i) => (
                    <tr key={`${t.stage}-${t.at}-${i}`}>
                      <td className={cn(td, 'pl-4')}>{t.stage}</td>
                      <td className={td}>{t.vendor ?? '—'}</td>
                      <td className={cn(td, 'text-right tabular-nums')}>{Math.round(t.duration_ms)}</td>
                      <td className={cn(td, 'text-right tabular-nums')}>{formatCost(t.cost_inr)}</td>
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </TableScroll>
        )}
      </Section>
    </div>
  )
}
