import { useId, useState } from 'react'
import { SendHorizontal } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

interface Props {
  onSend: (text: string) => void
  disabled?: boolean
  /** Words heard from a voice answer that didn't match, so the person can fix them and send. */
  initialText?: string
}

/** Free-text answer. The typed value lives here, so it survives a failed send (the parent keeps this mounted). */
export function TextReply({ onSend, disabled, initialText }: Props) {
  const [text, setText] = useState(initialText ?? '')
  const [error, setError] = useState(false)
  const id = useId()

  function submit(e: React.FormEvent) {
    e.preventDefault()
    const t = text.trim()
    if (!t) {
      setError(true)
      return
    }
    setError(false)
    onSend(t)
  }

  return (
    <form onSubmit={submit} className="flex flex-1 flex-col gap-1" noValidate>
      <label htmlFor={id} className="text-sm font-medium">
        या लिखकर बताएँ · <span lang="en">Or type your answer</span>
      </label>
      <div className="flex gap-2">
        <Input
          id={id}
          value={text}
          onChange={(e) => {
            setText(e.target.value)
            if (error) setError(false)
          }}
          maxLength={300}
          autoComplete="off"
          aria-invalid={error || undefined}
          aria-describedby={error ? `${id}-err` : undefined}
          className="h-12"
        />
        <Button type="submit" size="icon-lg" disabled={disabled} aria-label="भेजें · Send" title="भेजें · Send">
          <SendHorizontal aria-hidden="true" className="size-5" />
        </Button>
      </div>
      {error && (
        <p id={`${id}-err`} className="text-sm text-danger-text">
          कृपया कुछ लिखें · <span lang="en">Please type something first</span>
        </p>
      )}
    </form>
  )
}
