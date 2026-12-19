import { m } from 'motion/react'
import { bubbleSpring } from '@/lib/motion'

interface Props {
  voice: boolean
}

export function TypingIndicator({ voice }: Props) {
  return (
    <m.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={bubbleSpring}
      className="flex items-end gap-2"
      role="status"
    >
      <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-full bg-primary text-sm font-bold text-primary-foreground">
        पा
      </span>
      <div className="flex items-center gap-3 rounded-2xl rounded-bl-sm bg-bubble-bot px-4 py-3 text-bubble-bot-foreground">
        <span className="flex items-center gap-1.5" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <m.span
              key={i}
              className="block size-2 rounded-full bg-current"
              initial={{ opacity: 0.35, scale: 0.8 }}
              animate={{ opacity: [0.35, 1, 0.35], scale: [0.8, 1, 0.8] }}
              transition={{ duration: 1, repeat: Infinity, ease: 'easeInOut', delay: i * 0.16 }}
            />
          ))}
        </span>
        <span className="text-sm text-bubble-bot-muted">
          {voice ? (
            <>
              आपकी आवाज़ समझ रहे हैं… · <span lang="en">Listening to your answer…</span>
            </>
          ) : (
            <>
              सोच रहे हैं… · <span lang="en">Thinking…</span>
            </>
          )}
        </span>
      </div>
    </m.div>
  )
}
