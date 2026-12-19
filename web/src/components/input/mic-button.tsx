import type { CSSProperties } from 'react'
import { Loader2, Mic, Square } from 'lucide-react'
import { m } from 'motion/react'
import { MAX_RECORDING_MS, useRecorder, type RecorderStatus } from '@/hooks/use-recorder'
import { audioPlayer } from '@/lib/audio-player'
import { cn } from '@/lib/utils'

interface Props {
  onVoice: (audio: Blob, filename: string) => void
  disabled?: boolean
}

const RING_R = 28
const RING_C = 2 * Math.PI * RING_R

const MESSAGES: Partial<Record<RecorderStatus, { hi: string; en: string }>> = {
  denied: {
    hi: 'माइक की अनुमति नहीं मिली। कोई बात नहीं, बटन दबाकर या लिखकर जवाब दें।',
    en: 'Microphone access was not allowed. No problem: answer with the buttons or by typing.',
  },
  'no-mic': {
    hi: 'कोई माइक नहीं मिला। बटन दबाकर या लिखकर जवाब दें।',
    en: 'No microphone was found. Please answer with the buttons or by typing.',
  },
  unsupported: {
    hi: 'यह ब्राउज़र आवाज़ रिकॉर्ड नहीं कर सकता। बटन दबाकर या लिखकर जवाब दें।',
    en: 'This browser cannot record audio. Please answer with the buttons or by typing.',
  },
  'too-short': {
    hi: 'रिकॉर्डिंग बहुत छोटी थी। माइक दबाएँ, बोलें, फिर रोकें दबाएँ।',
    en: 'That was too short. Press the mic, speak, then press stop.',
  },
  error: {
    hi: 'माइक शुरू नहीं हो पाया। बटन दबाकर या लिखकर जवाब दें।',
    en: 'The microphone could not start. Please answer with the buttons or by typing.',
  },
}

export function MicButton({ onVoice, disabled }: Props) {
  const rec = useRecorder(onVoice)
  const recording = rec.status === 'recording'
  const requesting = rec.status === 'requesting'
  const secs = Math.max(0, Math.ceil(rec.remainingMs / 1000))
  const message = MESSAGES[rec.status]

  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        onClick={() => {
          if (!recording) audioPlayer.stop() // never record our own question audio
          void rec.toggle()
        }}
        disabled={disabled || requesting}
        className={cn(
          'inline-flex min-h-14 items-center gap-3 rounded-full border border-input bg-background py-1 pr-5 pl-1 text-left text-foreground shadow-xs transition-colors',
          'hover:bg-accent hover:text-accent-foreground disabled:pointer-events-none disabled:opacity-60',
        )}
      >
        <span className="relative grid size-12 shrink-0 place-items-center rounded-full bg-primary text-primary-foreground">
          {requesting ? (
            <Loader2 aria-hidden="true" className="size-5 animate-spin" />
          ) : recording ? (
            <Square aria-hidden="true" className="size-4 fill-current" />
          ) : (
            <Mic aria-hidden="true" className="size-5" />
          )}
          {recording && (
            <svg aria-hidden="true" viewBox="0 0 60 60" className="pointer-events-none absolute -inset-1.5 size-[calc(100%+0.75rem)] -rotate-90">
              <circle cx="30" cy="30" r={RING_R} fill="none" stroke="var(--border)" strokeWidth="3" />
              <circle
                className="countdown-ring"
                cx="30"
                cy="30"
                r={RING_R}
                fill="none"
                stroke="var(--ring)"
                strokeWidth="3"
                strokeLinecap="round"
                strokeDasharray={`${RING_C}px`}
                style={{ '--ring-length': `${RING_C}px`, animationDuration: `${MAX_RECORDING_MS}ms` } as CSSProperties}
              />
            </svg>
          )}
        </span>
        <span className="flex flex-col leading-tight">
          {recording ? (
            <>
              <span className="font-semibold">
                रोकें · <span lang="en">Stop</span>
              </span>
              <span className="flex items-center gap-1.5 text-sm text-muted-foreground">
                <m.span
                  aria-hidden="true"
                  className="block size-2 rounded-full bg-current"
                  animate={{ opacity: [1, 0.3, 1] }}
                  transition={{ duration: 1.2, repeat: Infinity, ease: 'easeInOut' }}
                />
                <span>
                  {secs} सेकंड बाकी · <span lang="en">{secs}s left</span>
                </span>
              </span>
            </>
          ) : requesting ? (
            <span className="font-semibold">
              माइक खुल रहा है… · <span lang="en">Opening mic…</span>
            </span>
          ) : (
            <>
              <span className="font-semibold">
                बोलकर बताएँ · <span lang="en">Speak</span>
              </span>
              <span className="text-sm text-muted-foreground">
                30 सेकंड तक · <span lang="en">up to 30 s</span>
              </span>
            </>
          )}
        </span>
      </button>
      <span role="status" className="sr-only">
        {recording ? 'रिकॉर्डिंग चालू है · Recording' : ''}
      </span>
      {message && (
        <p role="alert" className="max-w-prose text-sm text-foreground">
          {message.hi} <span lang="en" className="text-muted-foreground">{message.en}</span>
        </p>
      )}
    </div>
  )
}
