import { useId, useRef, useState, type ChangeEvent, type ReactNode } from 'react'
import {
  Camera,
  CircleAlert,
  CircleCheck,
  FileSearch,
  ImageUp,
  Lightbulb,
  Loader2,
  ShieldCheck,
  Trash2,
  TriangleAlert,
} from 'lucide-react'
import { Bi } from '@/components/bi'
import { Button } from '@/components/ui/button'
import type { CheckedDocument, DocIssue, DocState, DocumentCheck, DocumentsState } from '@/lib/api-types'
import { shrinkPhoto } from '@/lib/photo'
import { cn } from '@/lib/utils'

interface Props {
  documents: DocumentsState
  check: DocumentCheck | null
  /** Any request in flight: every button waits. */
  busy: boolean
  /** A document request in flight (reading a photo takes a few seconds). */
  working: boolean
  onAcceptNotice: () => Promise<boolean>
  onUpload: (image: Blob, filename: string, memberId: string) => Promise<boolean>
  onRemove: (id: string) => Promise<boolean>
  onUseAge: (memberId: string) => Promise<boolean>
}

const SEVERITY: Record<DocIssue['severity'], { Icon: typeof CircleAlert; hi: string; en: string; box: string; icon: string }> = {
  problem: {
    Icon: CircleAlert,
    hi: 'ज़रूरी',
    en: 'Must fix',
    box: 'border-destructive bg-background text-foreground',
    icon: 'text-danger-text',
  },
  warning: {
    Icon: TriangleAlert,
    hi: 'ध्यान दें',
    en: 'Check this',
    box: 'border-status-check-border bg-status-check-bg text-status-check-fg',
    icon: '',
  },
  tip: { Icon: Lightbulb, hi: 'सुझाव', en: 'Tip', box: 'border-input bg-muted text-foreground', icon: '' },
}

const DOC_STATE: Record<DocState, { Icon: typeof CircleAlert; hi: string; en: string; cls: string }> = {
  ok: {
    Icon: CircleCheck,
    hi: 'ठीक',
    en: 'OK',
    cls: 'border-status-eligible-bg bg-status-eligible-bg text-status-eligible-fg',
  },
  warning: {
    Icon: TriangleAlert,
    hi: 'ध्यान दें',
    en: 'Check',
    cls: 'border-status-check-border bg-status-check-bg text-status-check-fg',
  },
  problem: { Icon: CircleAlert, hi: 'ठीक करवाएँ', en: 'Fix', cls: 'border-destructive bg-background text-danger-text' },
}

function StateBadge({ state }: { state: DocState }) {
  const s = DOC_STATE[state]
  return (
    <span
      className={cn(
        'inline-flex shrink-0 items-center gap-1 rounded-full border-2 px-2.5 py-0.5 text-sm font-semibold whitespace-nowrap',
        s.cls,
      )}
    >
      <s.Icon aria-hidden="true" className="size-4" />
      <Bi hi={s.hi} en={s.en} />
    </span>
  )
}

function Heading({ children, id }: { children: ReactNode; id?: string }) {
  return (
    <h3 id={id} className="text-lg font-bold">
      {children}
    </h3>
  )
}

/** What was read from a photo, so the family can spot a misread. */
function ReadBack({ doc }: { doc: CheckedDocument }) {
  const sex = doc.sex === 'F' ? 'महिला · female' : doc.sex === 'M' ? 'पुरुष · male' : null
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-base">
      <dt className="text-muted-foreground">
        <Bi hi="दस्तावेज़" en="Document" />
      </dt>
      <dd className="font-medium">{doc.doc_hi}</dd>
      {doc.name_hi && (
        <>
          <dt className="text-muted-foreground">नाम (हिंदी)</dt>
          <dd className="font-medium">{doc.name_hi}</dd>
        </>
      )}
      {doc.name_en && (
        <>
          <dt className="text-muted-foreground">
            नाम <span lang="en">(English)</span>
          </dt>
          <dd lang="en" className="font-medium">
            {doc.name_en}
          </dd>
        </>
      )}
      {doc.birth && (
        <>
          <dt className="text-muted-foreground">
            <Bi hi="जन्म" en="Born" />
          </dt>
          <dd className="font-medium tabular-nums">{doc.birth}</dd>
        </>
      )}
      {sex && (
        <>
          <dt className="text-muted-foreground">
            <Bi hi="लिंग" en="Sex" />
          </dt>
          <dd className="font-medium">{sex}</dd>
        </>
      )}
      {doc.aadhaar_last4 && (
        <>
          <dt className="text-muted-foreground">
            <Bi hi="आधार" en="Aadhaar" />
          </dt>
          <dd className="font-mono">XXXX XXXX {doc.aadhaar_last4}</dd>
        </>
      )}
    </dl>
  )
}

function Notice({ onAccept, busy }: { onAccept: () => void; busy: boolean }) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border-2 border-input bg-background p-4 text-foreground">
      <Heading>
        फ़ोटो भेजने से पहले · <span lang="en">Before you send a photo</span>
      </Heading>
      <ul className="ml-5 flex list-disc flex-col gap-1.5 marker:text-muted-foreground">
        <li>
          फ़ोटो एक बार पढ़कर हटा दी जाती है — हम उसे सेव नहीं करते। पढ़ने के लिए फ़ोटो Groq की AI सेवा को भेजी जाती है (यह भारत के
          बाहर हो सकती है)।
        </li>
        <li>
          हम सिर्फ़ छपा हुआ नाम, जन्म तिथि, लिंग, दस्तावेज़ का प्रकार और आधार के आख़िरी 4 अंक रखते हैं — 60 दिन तक, या जब तक आप
          मिटा न दें।
        </li>
        <li>पूरा आधार, पैन, वोटर आईडी या बैंक खाता नंबर हम नहीं रखते। हो सके तो मास्क्ड आधार भेजें।</li>
        <li>हम यह नहीं जाँच सकते कि दस्तावेज़ असली है या नहीं।</li>
      </ul>
      <p lang="en" className="text-sm text-muted-foreground">
        The photo is read once and dropped — we never save it. To read it, the photo is sent to Groq’s AI service (which may
        be outside India). We keep only the printed name, date of birth, sex, document type and the last 4 Aadhaar digits,
        for 60 days or until you delete them — never a full Aadhaar, PAN, voter ID or account number. A masked Aadhaar is
        best. We can’t tell whether a document is genuine.
      </p>
      <Button size="lg" className="self-start" onClick={onAccept} disabled={busy}>
        <ShieldCheck aria-hidden="true" className="size-5" />
        <Bi hi="ठीक है, फ़ोटो जाँचें" en="OK, check photos" />
      </Button>
    </div>
  )
}

function Uploader({
  members,
  busy,
  working,
  onUpload,
}: Pick<Props, 'busy' | 'working' | 'onUpload'> & { members: DocumentsState['members'] }) {
  const [member, setMember] = useState<string | null>(members.length === 1 ? members[0].id : null)
  const cameraRef = useRef<HTMLInputElement>(null)
  const galleryRef = useRef<HTMLInputElement>(null)
  const group = useId()

  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    e.target.value = '' // the same photo can be chosen again
    if (!file || !member) return
    const { blob, filename } = await shrinkPhoto(file)
    await onUpload(blob, filename, member)
  }

  return (
    <div className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-base font-semibold">
          1. यह किसका दस्तावेज़ है? · <span lang="en">Whose document is this?</span>
        </legend>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {members.map((m) => {
            const on = member === m.id
            return (
              <label
                key={m.id}
                className={cn(
                  'flex min-h-12 cursor-pointer items-center rounded-lg border-2 px-4 py-2 has-[:focus-visible]:ring-4 has-[:focus-visible]:ring-ring/50',
                  on ? 'border-primary bg-primary text-primary-foreground' : 'border-input bg-background hover:bg-accent',
                )}
              >
                <input
                  type="radio"
                  name={group}
                  value={m.id}
                  checked={on}
                  onChange={() => setMember(m.id)}
                  disabled={busy}
                  className="sr-only"
                />
                {on && <CircleCheck aria-hidden="true" className="mr-2 size-5 shrink-0" />}
                <Bi layout="stacked" hi={m.label_hi} en={m.label_en} className="font-semibold" />
              </label>
            )
          })}
        </div>
      </fieldset>

      <div className="flex flex-col gap-2">
        <p className="text-base font-semibold">
          2. फ़ोटो · <span lang="en">Photo</span>
        </p>
        <p className="text-sm text-muted-foreground">
          सामने वाला हिस्सा, पूरा दस्तावेज़ फ़्रेम में, दिन की रोशनी में, बिना फ़्लैश ·{' '}
          <span lang="en">Front side, whole document in the frame, daylight, no flash</span>
        </p>
        <div className="flex flex-wrap gap-3">
          <Button size="lg" onClick={() => cameraRef.current?.click()} disabled={!member || busy}>
            <Camera aria-hidden="true" className="size-5" />
            <Bi hi="फ़ोटो लें" en="Take photo" />
          </Button>
          <Button size="lg" variant="outline" onClick={() => galleryRef.current?.click()} disabled={!member || busy}>
            <ImageUp aria-hidden="true" className="size-5" />
            <Bi hi="गैलरी से चुनें" en="Choose a photo" />
          </Button>
        </div>
        {!member && (
          <p className="text-sm text-muted-foreground">
            पहले व्यक्ति चुनें · <span lang="en">Choose the person first</span>
          </p>
        )}
        <input ref={cameraRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={onFile} tabIndex={-1} />
        <input ref={galleryRef} type="file" accept="image/*" className="hidden" onChange={onFile} tabIndex={-1} />
        <p aria-live="polite" className="min-h-6 text-base font-medium">
          {working && (
            <span className="inline-flex items-center gap-2">
              <Loader2 aria-hidden="true" className="size-4 animate-spin" />
              दस्तावेज़ देख रहे हैं… · <span lang="en">Reading your document…</span>
            </span>
          )}
        </p>
      </div>
    </div>
  )
}

function CheckOutcome({ check }: { check: DocumentCheck }) {
  const state: DocState | 'retake' =
    check.status === 'checked' && check.doc ? check.doc.state : check.status === 'checked' ? 'ok' : 'retake'
  const box =
    state === 'ok'
      ? 'border-status-eligible-bg'
      : state === 'problem'
        ? 'border-destructive'
        : 'border-status-check-border bg-status-check-bg text-status-check-fg'
  return (
    <div role="status" className={cn('flex flex-col gap-3 rounded-lg border-2 bg-background p-4', box)}>
      <div className="flex items-start gap-3">
        {state === 'retake' ? (
          <Camera aria-hidden="true" className="mt-1 size-5 shrink-0" />
        ) : (
          <StateBadge state={state} />
        )}
        <div className="flex flex-col gap-0.5">
          <p className="font-semibold">{check.text_hi}</p>
          <p lang="en" className="text-sm opacity-80">
            {check.text_en}
          </p>
        </div>
      </div>
      {check.doc && (
        <>
          <ReadBack doc={check.doc} />
          <p className="text-sm text-muted-foreground">
            कुछ गलत पढ़ा गया? साफ़ फ़ोटो दोबारा भेजें — वह पुरानी की जगह ले लेगी। ·{' '}
            <span lang="en">Something read wrongly? Send a clearer photo — it replaces this one.</span>
          </p>
        </>
      )}
      {check.status === 'checked' && check.issues.some((i) => i.severity !== 'tip') && (
        <p className="font-medium">
          क्या ठीक करना है, नीचे देखें। · <span lang="en">See below for what to fix.</span>
        </p>
      )}
    </div>
  )
}

function Issues({
  issues,
  busy,
  onUseAge,
}: {
  issues: DocIssue[]
  busy: boolean
  onUseAge: Props['onUseAge']
}) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <Heading id={id}>
        क्या ठीक करना है · <span lang="en">What to fix</span>
      </Heading>
      <ul className="flex flex-col gap-3">
        {issues.map((issue) => {
          const s = SEVERITY[issue.severity]
          return (
            <li
              key={`${issue.code}-${issue.doc_ids.join('-')}`}
              className={cn('flex gap-3 rounded-lg border-2 p-4', s.box)}
            >
              <s.Icon aria-hidden="true" className={cn('mt-1 size-5 shrink-0', s.icon)} />
              <div className="flex min-w-0 flex-col gap-1">
                <p className="text-sm font-semibold tracking-wide uppercase">
                  {s.hi} · <span lang="en">{s.en}</span>
                </p>
                <p>{issue.text_hi}</p>
                <p lang="en" className="text-sm opacity-80">
                  {issue.text_en}
                </p>
                {issue.action?.kind === 'use_doc_age' && (
                  <Button
                    variant="outline"
                    className="mt-2 self-start"
                    disabled={busy}
                    onClick={() => void onUseAge(issue.action!.member_id)}
                  >
                    <Bi
                      hi={`दस्तावेज़ वाली उम्र (${issue.action.age}) लगाएँ`}
                      en={`Use the document's age (${issue.action.age})`}
                    />
                  </Button>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function Checked({ docs, busy, onRemove }: { docs: CheckedDocument[]; busy: boolean; onRemove: Props['onRemove'] }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <Heading id={id}>
        जाँचे गए दस्तावेज़ · <span lang="en">Checked documents ({docs.length})</span>
      </Heading>
      <ul className="flex flex-col gap-2">
        {docs.map((d) => (
          <li key={d.id} className="flex items-center gap-3 rounded-lg border border-border bg-background p-3">
            <StateBadge state={d.state} />
            <div className="min-w-0 flex-1">
              <p className="font-semibold">
                {d.doc_hi} — {d.member_hi}
              </p>
              <p className="text-sm text-muted-foreground">
                {d.name_en ?? d.name_hi}
                {d.birth ? ` · ${d.birth}` : ''}
              </p>
            </div>
            <Button
              variant="ghost"
              size="icon"
              disabled={busy}
              onClick={() => void onRemove(d.id)}
              aria-label={`हटाएँ: ${d.doc_hi}, ${d.member_hi} · Remove ${d.doc_en} (${d.member_en})`}
            >
              <Trash2 aria-hidden="true" className="size-5" />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Missing({ items }: { items: DocumentsState['missing'] }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <Heading id={id}>
        अभी नहीं जाँचे · <span lang="en">Not checked yet</span>
      </Heading>
      <ul className="flex flex-col gap-2">
        {items.map((m) => (
          <li key={`${m.member_id ?? m.who_en}-${m.types.join(',')}`} className="flex items-start gap-2">
            <span aria-hidden="true" className="mt-1.5 size-3.5 shrink-0 rounded-sm border-2 border-input" />
            <span>
              <span className="font-semibold">
                {m.who_hi}: {m.doc_hi}
              </span>
              <span lang="en" className="text-sm text-muted-foreground">
                {' '}
                ({m.who_en}: {m.doc_en})
              </span>
              <span className="block text-sm text-muted-foreground">{m.schemes_hi.join(' · ')}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Under the results: check document photos against each other and the family's answers. */
export function DocumentsPanel({ documents, check, busy, working, onAcceptNotice, onUpload, onRemove, onUseAge }: Props) {
  const headingId = useId()
  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-5 rounded-xl border-2 border-input bg-card p-5 text-card-foreground"
    >
      <div className="flex items-start gap-3">
        <FileSearch aria-hidden="true" className="mt-1 size-6 shrink-0" />
        <div>
          <h2 id={headingId} className="text-xl font-bold">
            दस्तावेज़ जाँचें · <span lang="en">Check your documents</span>
          </h2>
          <p className="text-muted-foreground">
            आधार, पैन, वोटर आईडी, पासबुक की फ़ोटो भेजें — हम नाम, जन्म तिथि और उम्र आपस में मिलाकर बताएँगे कि दफ़्तर जाने से पहले
            क्या ठीक करवाना है। ·{' '}
            <span lang="en">
              Send photos of the Aadhaar, PAN, voter ID or passbook — we compare names, birth dates and ages and tell you what
              to fix before you go to the office.
            </span>
          </p>
        </div>
      </div>

      {!documents.notice_accepted ? (
        <Notice onAccept={() => void onAcceptNotice()} busy={busy} />
      ) : (
        <>
          <Uploader members={documents.members} busy={busy} working={working} onUpload={onUpload} />
          {check && <CheckOutcome check={check} />}
          {documents.issues.length > 0 ? (
            <Issues issues={documents.issues} busy={busy} onUseAge={onUseAge} />
          ) : (
            documents.checked.length > 1 && (
              <p className="flex items-center gap-2 font-medium">
                <CircleCheck aria-hidden="true" className="size-5 shrink-0" />
                जाँचे गए सब दस्तावेज़ आपस में मेल खाते हैं · <span lang="en">All checked documents agree</span>
              </p>
            )
          )}
          {documents.checked.length > 0 && <Checked docs={documents.checked} busy={busy} onRemove={onRemove} />}
          {documents.missing.length > 0 && <Missing items={documents.missing} />}
        </>
      )}

      <p className="flex items-start gap-2 border-t border-border pt-4 text-sm text-muted-foreground">
        <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <span>
          {documents.not_genuine_hi} फ़ोटो कभी सेव नहीं होती। ·{' '}
          <span lang="en">{documents.not_genuine_en} Photos are never saved.</span>
        </span>
      </p>
    </section>
  )
}
