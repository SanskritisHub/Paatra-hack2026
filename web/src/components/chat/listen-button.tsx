import { Loader2, Pause, Volume2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { audioPlayer, usePlayer } from '@/lib/audio-player'
import { cn } from '@/lib/utils'

interface Props {
  id: string
  url: string
  /** Visible label, Hindi + English. */
  label?: { hi: string; en: string }
  className?: string
  size?: 'sm' | 'default' | 'lg'
}

export function ListenButton({ id, url, label = { hi: 'सुनें', en: 'Listen' }, className, size = 'sm' }: Props) {
  const player = usePlayer()
  const active = player.id === id
  const loading = active && player.status === 'loading'
  const playing = active && player.status === 'playing'

  return (
    <Button
      type="button"
      variant="outline"
      size={size}
      className={cn('gap-2', className)}
      onClick={() => audioPlayer.toggle(id, url)}
    >
      {loading ? (
        <Loader2 aria-hidden="true" className="size-4 animate-spin" />
      ) : playing ? (
        <Pause aria-hidden="true" className="size-4" />
      ) : (
        <Volume2 aria-hidden="true" className="size-4" />
      )}
      {active ? (
        <span>
          रोकें · <span lang="en">Stop</span>
        </span>
      ) : (
        <span>
          {label.hi} · <span lang="en">{label.en}</span>
        </span>
      )}
    </Button>
  )
}
