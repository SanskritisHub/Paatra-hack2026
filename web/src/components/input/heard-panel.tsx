import { forwardRef } from 'react'
import { Check, Loader2, Mic, TriangleAlert } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Bi } from '@/components/bi'
import type { VoicePreview } from '@/lib/api-types'

interface Props {
  /** null while the voice note is being understood. */
  heard: VoicePreview | null
  /** What we filled in, in words ("गाँव", "पति, सास", "5 लोग"). */
  understoodAs?: string | null
  /** Not understood: what this question needs instead, in place of the general "couldn't match". */
  hint?: { hi: string; en: string } | null
  /** Shown for single answers: sends the filled answer. Omitted when the form below has its own Send. */
  onConfirm?: () => void
  disabled?: boolean
}

/**
 * Shows what the person said and what we filled in from it, before anything is sent.
 * They can send it, tap a different answer, edit the filled form, or speak again.
 */
export const HeardPanel = forwardRef<HTMLDivElement, Props>(function HeardPanel(
  { heard, understoodAs, hint, onConfirm, disabled },
  ref,
) {
  if (!heard) {
    return (
      <div ref={ref} role="status" className="flex items-center gap-3 rounded-xl border-2 border-dashed border-input p-4">
        <Loader2 aria-hidden="true" className="size-5 shrink-0 animate-spin" />
        <Bi hi="आपकी आवाज़ समझ रहे हैं…" en="Understanding what you said…" className="font-medium" />
      </div>
    )
  }

  const heardNothing = !heard.transcript
  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="status"
      className="flex flex-col gap-3 rounded-xl border-2 border-primary bg-card p-4 text-card-foreground outline-offset-4"
    >
      {heardNothing ? (
        <p className="flex items-start gap-2 font-medium">
          <TriangleAlert aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
          <Bi
            hi="आवाज़ साफ़ नहीं आई। माइक के पास साफ़ बोलें और फिर से कोशिश करें।"
            en="We couldn't hear that clearly. Speak close to the mic and try again."
          />
        </p>
      ) : (
        <>
          <p className="flex items-start gap-2">
            <Mic aria-hidden="true" className="mt-1 size-5 shrink-0" />
            <span>
              <span className="text-sm font-medium">
                आपने कहा · <span lang="en">You said</span>
              </span>
              <span className="block text-lg font-semibold">“{heard.transcript}”</span>
            </span>
          </p>
          {heard.understood && understoodAs ? (
            <p className="text-base">
              <Bi hi="हमने भरा:" en="We filled in:" /> <strong className="font-semibold">{understoodAs}</strong>
            </p>
          ) : hint ? (
            <p className="flex items-start gap-2 text-base font-medium">
              <TriangleAlert aria-hidden="true" className="mt-0.5 size-5 shrink-0" />
              <Bi hi={hint.hi} en={hint.en} />
            </p>
          ) : (
            <p className="text-base">
              <Bi
                hi="जवाब पक्का नहीं हुआ। फिर से बोलें, या नीचे से चुनें या लिखें।"
                en="We couldn't match an answer. Speak again, or choose or type below."
              />
            </p>
          )}
        </>
      )}

      {heard.understood && onConfirm && (
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" size="lg" onClick={onConfirm} disabled={disabled}>
            <Check aria-hidden="true" className="size-5" />
            <Bi hi="सही है, भेजें" en="Correct, send" />
          </Button>
          <span className="text-sm text-muted-foreground">
            <Bi hi="गलत है? दूसरा बटन दबाएँ या फिर से बोलें।" en="Wrong? Tap another answer or speak again." />
          </span>
        </div>
      )}
      {heard.understood && !onConfirm && (
        <p className="text-sm text-muted-foreground">
          <Bi hi="नीचे जाँचें, ज़रूरत हो तो बदलें, फिर भेजें दबाएँ।" en="Check below, change anything if needed, then press Send." />
        </p>
      )}
    </div>
  )
})
