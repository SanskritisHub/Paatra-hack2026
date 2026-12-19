import type { ReactNode } from 'react'
import {
  CircleAlert,
  CircleCheck,
  ClipboardCheck,
  ExternalLink,
  FileCheck,
  Lightbulb,
  MapPin,
  ShieldCheck,
  TriangleAlert,
  User,
  Users,
} from 'lucide-react'
import { Card } from '@/components/ui/card'
import { Bi } from '@/components/bi'
import type { DocStatusLine, ResultItem } from '@/lib/api-types'
import { formatDate, formatRupees } from '@/lib/format'
import { StatusBadge } from './status-badge'

function SectionTitle({ icon, hi, en }: { icon: ReactNode; hi: string; en: string }) {
  return (
    <h4 className="mb-1.5 flex items-center gap-2 text-base font-semibold">
      {icon}
      <span>
        {hi} · <span lang="en">{en}</span>
      </span>
    </h4>
  )
}

const LINE_STATE: Record<DocStatusLine['state'], { sr: string; title?: string }> = {
  ok: { sr: 'जाँचा, ठीक · checked, OK', title: 'जाँचा, ठीक · Checked, OK' },
  warning: { sr: 'जाँचा, ध्यान दें · checked, needs attention', title: 'ध्यान दें · Needs attention' },
  problem: { sr: 'जाँचा, ठीक करवाना ज़रूरी · checked, must be fixed', title: 'ठीक करवाएँ · Must be fixed' },
  missing: { sr: 'अभी नहीं जाँचा · not checked yet' },
  not_checkable: { sr: '' },
}

function LineIcon({ state }: { state: DocStatusLine['state'] }) {
  if (state === 'ok') return <CircleCheck aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-primary" />
  if (state === 'warning') return <TriangleAlert aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
  if (state === 'problem') return <CircleAlert aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-danger-text" />
  return <span aria-hidden="true" className="mt-1.5 size-3.5 shrink-0 rounded-sm border-2 border-input" />
}

export function SchemeCard({ item }: { item: ResultItem }) {
  // Without a document check (e.g. older responses) every line is shown as a plain checkbox.
  const docLines: Pick<DocStatusLine, 'label_hi' | 'state' | 'missing_for'>[] =
    item.doc_status ?? item.documents_hi.map((d) => ({ label_hi: d, state: 'not_checkable', missing_for: [] }))
  const titleId = `scheme-${item.scheme_id}-${item.member?.id ?? 'family'}`
  return (
    <Card aria-labelledby={titleId} className="gap-0 overflow-hidden py-0" role="article">
      {/* Header */}
      <div className="flex items-start gap-3 p-5 pb-4">
        {item.rank !== null && (
          <span
            className="grid size-10 shrink-0 place-items-center rounded-full bg-primary text-lg font-bold text-primary-foreground tabular-nums"
            aria-label={`क्रम ${item.rank} · Rank ${item.rank}`}
          >
            {item.rank}
          </span>
        )}
        <div className="min-w-0 flex-1">
          <h3 id={titleId} className="text-xl font-bold">
            {item.name_hi}
          </h3>
          <p lang="en" className="text-sm text-muted-foreground">
            {item.name_en}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <StatusBadge status={item.status} />
            <span className="inline-flex items-center rounded-full border border-input px-3 py-0.5 text-sm font-medium">
              {item.level === 'central' ? (
                <Bi hi="केंद्र सरकार" en="Central" />
              ) : (
                <Bi hi="राज्य सरकार" en="State" />
              )}
            </span>
            <span className="inline-flex items-center gap-1.5 text-sm">
              {item.member ? (
                <>
                  <User aria-hidden="true" className="size-4" />
                  <Bi hi={`${item.member.relation_hi}, ${item.member.age} साल`} en={`${item.member.age} yrs`} />
                </>
              ) : (
                <>
                  <Users aria-hidden="true" className="size-4" />
                  <Bi hi="पूरा परिवार" en="Whole family" />
                </>
              )}
            </span>
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-4 px-5 pb-5">
        {/* Benefit */}
        <div className="rounded-lg bg-muted p-4 text-foreground">
          <p className="text-sm font-semibold text-muted-foreground">
            लाभ · <span lang="en">Benefit</span>
          </p>
          <p className="text-lg font-semibold">{item.benefit_hi}</p>
          <p lang="en" className="text-sm text-muted-foreground">
            {item.benefit_en}
          </p>
          {item.annual_value_inr ? (
            <p className="mt-1 text-sm font-medium">
              लगभग {formatRupees(item.annual_value_inr)} सालाना ·{' '}
              <span lang="en">about {formatRupees(item.annual_value_inr)} a year</span>
            </p>
          ) : null}
        </div>

        {/* Why */}
        {item.why_hi.length > 0 && (
          <div>
            <SectionTitle icon={<Lightbulb aria-hidden="true" className="size-5" />} hi="क्यों" en="Why" />
            <ul className="ml-1 flex list-inside list-disc flex-col gap-1 marker:text-muted-foreground">
              {item.why_hi.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Documents */}
        {docLines.length > 0 && (
          <div>
            <SectionTitle icon={<FileCheck aria-hidden="true" className="size-5" />} hi="ज़रूरी काग़ज़" en="Documents" />
            <ul className="grid gap-1 sm:grid-cols-2">
              {docLines.map((line) => (
                <li key={line.label_hi} className="flex items-start gap-2" title={LINE_STATE[line.state].title}>
                  <LineIcon state={line.state} />
                  <span>
                    {line.label_hi}
                    {LINE_STATE[line.state].sr && <span className="sr-only"> ({LINE_STATE[line.state].sr})</span>}
                    {line.state === 'missing' && line.missing_for.length > 0 && (
                      <span className="block text-sm text-muted-foreground">
                        बाकी: {line.missing_for.map((m) => m.label_hi).join(', ')}
                      </span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
            {item.doc_status?.some((l) => l.state !== 'not_checkable') && (
              <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <CircleCheck aria-hidden="true" className="size-4 text-primary" /> जाँचा, ठीक
                </span>
                <span className="inline-flex items-center gap-1">
                  <TriangleAlert aria-hidden="true" className="size-4" /> ध्यान दें
                </span>
                <span className="inline-flex items-center gap-1">
                  <CircleAlert aria-hidden="true" className="size-4 text-danger-text" /> ठीक करवाएँ
                </span>
                <span className="inline-flex items-center gap-1">
                  <span aria-hidden="true" className="size-3 rounded-sm border-2 border-input" /> अभी नहीं जाँचा
                </span>
              </p>
            )}
          </div>
        )}

        {/* Where to apply */}
        {item.how_to_apply_hi && (
          <div>
            <SectionTitle icon={<MapPin aria-hidden="true" className="size-5" />} hi="कहाँ आवेदन करें" en="Where to apply" />
            <p>{item.how_to_apply_hi}</p>
          </div>
        )}

        {/* What to do (facts a family can't answer themselves) */}
        {item.actions_hi.length > 0 && (
          <div className="rounded-lg border-2 border-status-check-border bg-status-check-bg p-4 text-status-check-fg">
            <SectionTitle icon={<ClipboardCheck aria-hidden="true" className="size-5" />} hi="आपको क्या करना है" en="What to do" />
            <ul className="flex flex-col gap-1">
              {item.actions_hi.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Conflicts */}
        {item.conflicts_hi.length > 0 && (
          <div className="rounded-lg border-2 border-input bg-background p-4 text-foreground">
            <SectionTitle icon={<TriangleAlert aria-hidden="true" className="size-5" />} hi="ध्यान दें" en="Please note" />
            <ul className="flex flex-col gap-1">
              {item.conflicts_hi.map((c) => (
                <li key={c}>{c}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Source */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-border px-5 py-3 text-sm">
        <a
          href={item.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex min-h-11 items-center gap-1.5 rounded-sm font-semibold text-primary underline underline-offset-4"
        >
          <ShieldCheck aria-hidden="true" className="size-4 shrink-0" />
          {item.source_title}
          <ExternalLink aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="sr-only"> (नई टैब में खुलेगा · opens in a new tab)</span>
        </a>
        <span className="text-muted-foreground">
          जाँचा गया · <span lang="en">checked {formatDate(item.last_checked)}</span>
        </span>
        {item.verification === 'single_check_pending_second' && (
          <span className="inline-flex items-center rounded-full border border-input px-2.5 py-0.5 text-sm font-medium text-foreground">
            <Bi hi="दूसरी जाँच बाकी" en="Second check pending" />
          </span>
        )}
      </div>
    </Card>
  )
}
