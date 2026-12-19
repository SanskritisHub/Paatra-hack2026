import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, m } from 'motion/react'
import { Undo2 } from 'lucide-react'
import { Bi } from '@/components/bi'
import { Button } from '@/components/ui/button'
import type { InputSpec, TurnRequest, VoicePreview } from '@/lib/api-types'
import type { Pending } from '@/hooks/use-paatra'
import { setWillChange, swapTransition } from '@/lib/motion'
import { ChoiceButtons } from './choice-buttons'
import { HeardPanel } from './heard-panel'
import { MembersEditor } from './members-editor'
import { MicButton } from './mic-button'
import { MultiChoice } from './multi-choice'
import { NumberAnswer } from './number-answer'
import { TextReply } from './text-reply'

interface Props {
  input: InputSpec
  questionKey: string
  /** The question being answered (Hindi), used as the group's accessible name. */
  questionText: string
  pending: Pending
  onSend: (req: TurnRequest) => Promise<boolean>
  /** Old one-step voice turn (still used by the number question). */
  onVoice: (audio: Blob, filename: string) => Promise<boolean>
  /** Hear a spoken answer and say what it would fill in, without sending it. */
  onPreviewVoice: (audio: Blob, filename: string) => Promise<VoicePreview | null>
  /** Move focus into the new question (only after the user has answered something). */
  autoFocus: boolean
  /** Show "Back": take the last answer back and ask that question again. */
  canUndo: boolean
  onBack: () => Promise<boolean>
}

export function InputArea(props: Props) {
  return (
    <AnimatePresence mode="wait" initial={false}>
      {props.input.kind !== 'none' && <QuestionPanel key={props.questionKey} {...props} />}
    </AnimatePresence>
  )
}

/** Words for what a spoken answer filled in, shown back to the person before they send it. */
function describe(input: InputSpec, heard: VoicePreview): string | null {
  const p = heard.proposal
  if (!heard.understood || p.kind !== input.kind) return null
  if ((input.kind === 'consent' || input.kind === 'buttons') && p.value) {
    return input.options.find((o) => o.value === p.value)?.label_hi ?? null
  }
  if (input.kind === 'multi') {
    if (p.value) return input.exclusive.find((o) => o.value === p.value)?.label_hi ?? null
    const labels = (p.values ?? []).map((v) => input.options.find((o) => o.value === v)?.label_hi).filter(Boolean)
    return labels.length ? labels.join(', ') : null
  }
  if (input.kind === 'members' && p.members?.length) {
    const rel = (r: string) => input.relations.find((x) => x.value === r)?.label_hi ?? r
    return p.members.map((x) => `${rel(x.relation)} ${x.age}`).join(', ')
  }
  return null
}

function QuestionPanel({
  input,
  questionText,
  pending,
  onSend,
  onVoice,
  onPreviewVoice,
  autoFocus,
  canUndo,
  onBack,
}: Props) {
  const ref = useRef<HTMLElement>(null)
  const heardRef = useRef<HTMLDivElement>(null)
  const [chosen, setChosen] = useState<string | null>(null)
  const [heard, setHeard] = useState<VoicePreview | null>(null)
  const [hearing, setHearing] = useState(false)
  // Bumped on every voice answer: remounts the filled-in parts with the new answer.
  const [round, setRound] = useState(0)
  const busy = pending !== 'idle'

  useEffect(() => {
    if (autoFocus) ref.current?.focus({ preventScroll: true })
    // Focus once, when this question appears.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // After a voice answer, move focus to what we heard, so it is seen and read out first.
  useEffect(() => {
    if (round > 0) heardRef.current?.focus({ preventScroll: false })
  }, [round])

  async function choose(value: string) {
    if (busy) return
    setChosen(value)
    const ok = await onSend({ kind: 'button', value })
    if (!ok) setChosen(null)
  }

  async function hear(audio: Blob, filename: string) {
    if (busy || hearing) return
    setHearing(true)
    setHeard(null)
    const res = await onPreviewVoice(audio, filename)
    setHearing(false)
    if (res) {
      setHeard(res)
      setRound((n) => n + 1)
    }
  }

  const proposal = heard && heard.understood && heard.proposal.kind === input.kind ? heard.proposal : null
  const understoodAs = heard ? describe(input, heard) : null
  const single = proposal?.value && (input.kind === 'consent' || input.kind === 'buttons' || input.kind === 'multi')
  // Not understood: the question's own explanation, e.g. "a district name isn't enough: village or town?"
  const hint =
    heard && !proposal && heard.proposal.hint_hi ? { hi: heard.proposal.hint_hi, en: heard.proposal.hint_en ?? '' } : null
  const heardPanel = (hearing || heard) && (
    <HeardPanel
      ref={heardRef}
      heard={hearing ? null : heard}
      understoodAs={understoodAs}
      hint={hint}
      onConfirm={single && proposal?.value ? () => void choose(proposal.value as string) : undefined}
      disabled={busy}
    />
  )
  const mic = <MicButton onVoice={(a, f) => void hear(a, f)} disabled={busy || hearing} />
  const textReply = (
    <TextReply
      key={`text-${round}`}
      initialText={heard && !proposal ? heard.transcript : undefined}
      onSend={(text) => void (!busy && onSend({ kind: 'text', text }))}
    />
  )

  return (
    <m.section
      ref={ref}
      tabIndex={-1}
      aria-label={`आपका जवाब: ${questionText}`}
      aria-busy={busy}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -4 }}
      transition={swapTransition}
      onAnimationStart={() => setWillChange(ref.current, true)}
      onAnimationComplete={() => setWillChange(ref.current, false)}
      className="flex flex-col gap-5 rounded-2xl outline-offset-4"
    >
      {heardPanel}

      {input.kind === 'consent' && (
        <>
          <ChoiceButtons
            options={input.options}
            onChoose={(v) => void choose(v)}
            emphasizeFirst
            chosen={chosen}
            proposed={proposal?.value}
          />
          {mic}
        </>
      )}

      {input.kind === 'buttons' && (
        <>
          <ChoiceButtons options={input.options} onChoose={(v) => void choose(v)} chosen={chosen} proposed={proposal?.value} />
          {(input.allow_text || input.allow_voice) && (
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end">
              {input.allow_text && textReply}
              {input.allow_voice && mic}
            </div>
          )}
        </>
      )}

      {input.kind === 'multi' && (
        <>
          <MultiChoice
            key={`multi-${round}`}
            options={input.options}
            exclusive={input.exclusive}
            initial={proposal?.values ?? input.previous?.values}
            onSend={(v) => void choose(v)}
            disabled={busy}
          />
          {(input.allow_text || input.allow_voice) && (
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end">
              {input.allow_text && textReply}
              {input.allow_voice && mic}
            </div>
          )}
        </>
      )}

      {input.kind === 'number' && (
        <NumberAnswer
          spec={input}
          onSubmit={(value) => void (!busy && onSend({ kind: 'number', value }))}
          onVoice={(a, f) => void onVoice(a, f)}
          voiceDisabled={busy}
        />
      )}

      {input.kind === 'members' && (
        <>
          <div className="flex flex-col gap-2">
            <p className="text-sm font-medium">
              पूरा परिवार एक बार में बोलें, जैसे: “मैं 34, पति 38, बेटी 15” ·{' '}
              <span lang="en">Say the whole family at once</span>
            </p>
            {mic}
          </div>
          <MembersEditor
            key={`family-${round}`}
            spec={input}
            initial={proposal?.members ?? input.previous?.members}
            onSubmit={(members) => void (!busy && onSend({ kind: 'members', members }))}
          />
        </>
      )}

      {canUndo && (
        <div className="border-t border-border pt-4">
          <Button type="button" variant="outline" onClick={() => void onBack()} disabled={busy}>
            <Undo2 aria-hidden="true" className="size-4" />
            <Bi hi="पिछला सवाल" en="Back" />
          </Button>
          <p className="mt-2 text-sm text-muted-foreground">
            <Bi hi="पिछले जवाब में गलती हो तो यहाँ से बदलें।" en="Made a mistake in your last answer? Change it here." />
          </p>
        </div>
      )}
    </m.section>
  )
}
