import { useEffect, useId, useRef, useState } from 'react'
import { Check, CircleAlert, SendHorizontal, Trash2, UserPlus } from 'lucide-react'
import { m } from 'motion/react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import type { InputSpec, MemberInput, Relation, Sex } from '@/lib/api-types'
import { Bi } from '@/components/bi'
import { normalizeDigits } from '@/lib/digits'
import { bubbleSpring } from '@/lib/motion'
import { cn } from '@/lib/utils'

type MembersSpec = Extract<InputSpec, { kind: 'members' }>

interface Row {
  key: string
  relation: Relation | ''
  age: string
  sex: Sex | ''
}

interface RowErrors {
  relation?: string
  age?: string
  sex?: string
}

const MAX_MEMBERS = 20

const SEXES: { value: Sex; hi: string; en: string }[] = [
  { value: 'F', hi: 'महिला', en: 'Female' },
  { value: 'M', hi: 'पुरुष', en: 'Male' },
  { value: 'O', hi: 'अन्य', en: 'Other' },
]

let rowSeq = 0
const newKey = () => `row-${++rowSeq}`

function validate(rows: Row[]): { rows: Record<string, RowErrors>; general: string[]; count: number } {
  const out: Record<string, RowErrors> = {}
  let count = 0
  for (const r of rows) {
    const e: RowErrors = {}
    if (!r.relation) e.relation = 'रिश्ता चुनें · Choose a relation'
    const age = r.age.trim() === '' ? NaN : Number(r.age)
    if (r.age.trim() === '') e.age = 'उम्र लिखें · Enter the age'
    else if (!Number.isInteger(age) || age < 0 || age > 120) e.age = 'उम्र 0 से 120 के बीच हो · Age must be 0 to 120'
    if (!r.sex) e.sex = 'लिंग चुनें · Choose the sex'
    const n = Object.keys(e).length
    if (n) out[r.key] = e
    count += n
  }
  const general: string[] = []
  if (rows.filter((r) => r.relation === 'self').length > 1) {
    general.push('"स्वयं" सिर्फ़ एक बार चुनें · Choose "Self" only once')
  }
  return { rows: out, general, count: count + general.length }
}

interface Props {
  spec: MembersSpec
  onSubmit: (members: MemberInput[]) => void
  /** Family filled in from a spoken answer (remount with a new key to apply a new one). */
  initial?: { relation: Relation; age: number; sex: Sex | null }[]
}

export function MembersEditor({ spec, onSubmit, initial }: Props) {
  const baseId = useId()
  const selfSex = spec.relations.find((r) => r.value === 'self')?.default_sex ?? ''
  const [rows, setRows] = useState<Row[]>(() =>
    initial?.length
      ? initial.slice(0, MAX_MEMBERS).map((m) => ({ key: newKey(), relation: m.relation, age: String(m.age), sex: m.sex ?? '' }))
      : [{ key: newKey(), relation: 'self', age: '', sex: selfSex }],
  )
  const [showErrors, setShowErrors] = useState(false)
  const [focusKey, setFocusKey] = useState<string | null>(null)
  const addRef = useRef<HTMLButtonElement>(null)
  const summaryRef = useRef<HTMLDivElement>(null)

  const result = validate(rows)
  const errors = showErrors ? result : { rows: {}, general: [], count: 0 }

  useEffect(() => {
    if (!focusKey) return
    document.getElementById(`${baseId}-${focusKey}-relation`)?.focus()
    setFocusKey(null)
  }, [focusKey, baseId])

  function update(key: string, patch: Partial<Row>) {
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))
  }

  function changeRelation(key: string, relation: Relation) {
    const def = spec.relations.find((r) => r.value === relation)?.default_sex
    update(key, def ? { relation, sex: def } : { relation })
  }

  function addRow() {
    if (rows.length >= MAX_MEMBERS) return
    const key = newKey()
    setRows((rs) => [...rs, { key, relation: '', age: '', sex: '' }])
    setFocusKey(key)
  }

  function removeRow(key: string) {
    setRows((rs) => rs.filter((r) => r.key !== key))
    addRef.current?.focus()
  }

  function submit(e: React.FormEvent) {
    e.preventDefault()
    if (result.count > 0) {
      setShowErrors(true)
      // Move focus to the error summary so keyboard and screen-reader users hear what to fix.
      requestAnimationFrame(() => summaryRef.current?.focus())
      return
    }
    onSubmit(rows.map((r) => ({ relation: r.relation as Relation, age: Number(r.age), sex: r.sex as Sex })))
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {showErrors && errors.count > 0 && (
        <div
          ref={summaryRef}
          tabIndex={-1}
          role="alert"
          className="flex items-start gap-2 rounded-lg border-2 border-danger-text bg-background p-3 text-danger-text"
        >
          <CircleAlert aria-hidden="true" className="mt-1 size-5 shrink-0" />
          <div>
            <p className="font-semibold">
              कृपया {errors.count} {errors.count === 1 ? 'ग़लती' : 'ग़लतियाँ'} ठीक करें ·{' '}
              <span lang="en">
                Please fix {errors.count} {errors.count === 1 ? 'problem' : 'problems'}
              </span>
            </p>
            {errors.general.map((g) => (
              <p key={g} className="text-sm">
                {g}
              </p>
            ))}
          </div>
        </div>
      )}

      <ol className="flex flex-col gap-3">
        {rows.map((row, i) => {
          const rowErr = (errors.rows as Record<string, RowErrors>)[row.key] ?? {}
          const fid = `${baseId}-${row.key}`
          return (
            <m.li
              key={row.key}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={bubbleSpring}
              className="rounded-xl border border-border bg-card p-4"
            >
              <fieldset className="flex flex-col gap-3">
                <legend className="mb-2 flex w-full items-center justify-between">
                  <span className="font-semibold">
                    व्यक्ति {i + 1} · <span lang="en">Person {i + 1}</span>
                  </span>
                </legend>

                <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_7rem]">
                  <div className="flex flex-col gap-1">
                    <label htmlFor={`${fid}-relation`} className="text-sm font-medium">
                      रिश्ता · <span lang="en">Relation</span>
                    </label>
                    <select
                      id={`${fid}-relation`}
                      value={row.relation}
                      onChange={(e) => changeRelation(row.key, e.target.value as Relation)}
                      aria-invalid={rowErr.relation ? true : undefined}
                      aria-describedby={rowErr.relation ? `${fid}-relation-err` : undefined}
                      className={cn(
                        'h-12 w-full rounded-md border border-input bg-background px-3 text-base text-foreground',
                        rowErr.relation && 'border-2 border-danger-text',
                      )}
                    >
                      <option value="" disabled>
                        चुनें · Choose
                      </option>
                      {spec.relations.map((r) => (
                        <option key={r.value} value={r.value}>
                          {r.label_hi} · {r.label_en}
                        </option>
                      ))}
                    </select>
                    {rowErr.relation && <FieldError id={`${fid}-relation-err`} text={rowErr.relation} />}
                  </div>

                  <div className="flex flex-col gap-1">
                    <label htmlFor={`${fid}-age`} className="text-sm font-medium">
                      उम्र (साल) · <span lang="en">Age</span>
                    </label>
                    <Input
                      id={`${fid}-age`}
                      inputMode="numeric"
                      autoComplete="off"
                      maxLength={3}
                      value={row.age}
                      onChange={(e) => update(row.key, { age: normalizeDigits(e.target.value, false) })}
                      aria-invalid={rowErr.age ? true : undefined}
                      aria-describedby={rowErr.age ? `${fid}-age-err` : undefined}
                      className="h-12 text-lg tabular-nums"
                    />
                    {rowErr.age && <FieldError id={`${fid}-age-err`} text={rowErr.age} />}
                  </div>
                </div>

                <div className="flex flex-col gap-1">
                  <span id={`${fid}-sex-label`} className="text-sm font-medium">
                    लिंग · <span lang="en">Sex</span>
                  </span>
                  <ToggleGroup
                    type="single"
                    variant="outline"
                    spacing={2}
                    value={row.sex}
                    onValueChange={(v) => v && update(row.key, { sex: v as Sex })}
                    aria-labelledby={`${fid}-sex-label`}
                    aria-describedby={rowErr.sex ? `${fid}-sex-err` : undefined}
                    className="flex-wrap"
                  >
                    {SEXES.map((s) => (
                      <ToggleGroupItem key={s.value} value={s.value} className="min-h-11 gap-1.5 px-4 text-base">
                        {row.sex === s.value && <Check aria-hidden="true" className="size-4" />}
                        {s.hi} <span lang="en" className="text-sm">{s.en}</span>
                      </ToggleGroupItem>
                    ))}
                  </ToggleGroup>
                  {rowErr.sex && <FieldError id={`${fid}-sex-err`} text={rowErr.sex} />}
                </div>

                {rows.length > 1 && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => removeRow(row.key)}
                    className="self-start text-danger-text hover:bg-muted hover:text-danger-text"
                  >
                    <Trash2 aria-hidden="true" className="size-4" />
                    <Bi hi="हटाएँ" en={`Remove person ${i + 1}`} />
                  </Button>
                )}
              </fieldset>
            </m.li>
          )
        })}
      </ol>

      <div className="flex flex-wrap items-center gap-3">
        <Button ref={addRef} type="button" variant="outline" size="lg" onClick={addRow} disabled={rows.length >= MAX_MEMBERS}>
          <UserPlus aria-hidden="true" className="size-5" />
          <Bi hi="व्यक्ति जोड़ें" en="Add person" />
        </Button>
        <Button type="submit" size="lg">
          <SendHorizontal aria-hidden="true" className="size-5" />
          <Bi hi="भेजें" en={`Send (${rows.length})`} />
        </Button>
      </div>
    </form>
  )
}

function FieldError({ id, text }: { id: string; text: string }) {
  return (
    <p id={id} className="flex items-center gap-1.5 text-sm font-medium text-danger-text">
      <CircleAlert aria-hidden="true" className="size-4 shrink-0" />
      {text}
    </p>
  )
}
