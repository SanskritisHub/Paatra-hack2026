import { useRef } from 'react'
import { AnimatePresence, m } from 'motion/react'
import type { ChatMessage } from '@/lib/api-types'
import { bubbleSpring, setWillChange } from '@/lib/motion'
import { cn } from '@/lib/utils'
import { ListenButton } from './listen-button'
import { TypingIndicator } from './typing-indicator'

function Bubble({ msg }: { msg: ChatMessage }) {
  const ref = useRef<HTMLLIElement>(null)
  const isBot = msg.role === 'bot'
  return (
    <m.li
      ref={ref}
      id={`msg-${msg.id}`}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={bubbleSpring}
      onAnimationStart={() => setWillChange(ref.current, true)}
      onAnimationComplete={() => setWillChange(ref.current, false)}
      className={cn('flex scroll-mt-[calc(var(--header-h,4rem)+1rem)] items-end gap-2', isBot ? 'justify-start' : 'justify-end')}
    >
      {isBot && (
        <span
          aria-hidden="true"
          className="grid size-8 shrink-0 place-items-center rounded-full bg-primary text-sm font-bold text-primary-foreground"
        >
          पा
        </span>
      )}
      <div
        className={cn(
          'max-w-[85%] rounded-2xl px-4 py-3 shadow-xs',
          isBot
            ? 'rounded-bl-sm bg-bubble-bot text-bubble-bot-foreground'
            : 'rounded-br-sm bg-bubble-user text-bubble-user-foreground',
        )}
      >
        <span className="sr-only">{isBot ? 'पात्र: ' : 'आप: '}</span>
        <p className="text-base whitespace-pre-line">{msg.text_hi}</p>
        {msg.text_en && (
          <p lang="en" className={cn('mt-1 text-sm', isBot ? 'text-bubble-bot-muted' : 'text-bubble-user-muted')}>
            {msg.text_en}
          </p>
        )}
        {isBot && msg.audio_url && <ListenButton id={msg.id} url={msg.audio_url} className="mt-2" />}
      </div>
    </m.li>
  )
}

interface Props {
  messages: ChatMessage[]
  typing: 'none' | 'text' | 'voice'
}

export function MessageList({ messages, typing }: Props) {
  return (
    <div className="flex flex-col gap-3">
      <ol aria-label="बातचीत · Conversation" className="flex flex-col gap-3">
        {messages.map((msg) => (
          <Bubble key={msg.id} msg={msg} />
        ))}
      </ol>
      <AnimatePresence initial={false}>
        {typing !== 'none' && <TypingIndicator key="typing" voice={typing === 'voice'} />}
      </AnimatePresence>
    </div>
  )
}
