import { useRef, useState } from 'react'
import { Loader2, Trash2 } from 'lucide-react'
import { Bi } from '@/components/bi'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'

interface Props {
  onConfirm: () => Promise<boolean>
  deleting: boolean
}

export function DeleteDataDialog({ onConfirm, deleting }: Props) {
  const [open, setOpen] = useState(false)
  const cancelRef = useRef<HTMLButtonElement>(null)

  async function confirm() {
    const ok = await onConfirm()
    if (ok) setOpen(false)
  }

  return (
    <Dialog open={open} onOpenChange={(v) => !deleting && setOpen(v)}>
      <DialogTrigger asChild>
        <Button variant="destructive" size="sm" className="gap-2">
          <Trash2 aria-hidden="true" className="size-4" />
          <span>
            मेरा डेटा मिटाएँ<span className="hidden sm:inline"> · <span lang="en">Delete my data</span></span>
          </span>
        </Button>
      </DialogTrigger>
      <DialogContent
        className="sm:max-w-md"
        onOpenAutoFocus={(e) => {
          // Safer default for a destructive action: focus Cancel, not Delete.
          e.preventDefault()
          cancelRef.current?.focus()
        }}
      >
        <DialogHeader>
          <DialogTitle className="pr-10 text-xl">
            सारा डेटा मिटाएँ? · <span lang="en">Delete all your data?</span>
          </DialogTitle>
          <DialogDescription className="text-base text-muted-foreground">
            इस बातचीत की सारी जानकारी (जवाब, परिवार की जानकारी, आवाज़) सर्वर से मिटा दी जाएगी और बातचीत
            फिर से शुरू होगी। यह वापस नहीं होगा।
            <span lang="en" className="mt-2 block text-sm">
              Everything from this conversation (answers, family details, voice) will be deleted from the server and the
              chat will start over. This cannot be undone.
            </span>
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="gap-3">
          <Button ref={cancelRef} variant="outline" onClick={() => setOpen(false)} disabled={deleting}>
            <Bi hi="रद्द करें" en="Cancel" />
          </Button>
          <Button variant="destructive" onClick={() => void confirm()} disabled={deleting} aria-busy={deleting}>
            {deleting ? (
              <Loader2 aria-hidden="true" className="size-4 animate-spin" />
            ) : (
              <Trash2 aria-hidden="true" className="size-4" />
            )}
            {deleting ? 'मिटा रहे हैं… · Deleting…' : 'हाँ, मिटाएँ · Yes, delete'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
