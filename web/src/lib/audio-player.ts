import { useSyncExternalStore } from 'react'
import { toast } from 'sonner'

// One shared <audio> element for the whole app, so only one message plays at a time.

export interface PlayerSnapshot {
  id: string | null
  status: 'idle' | 'loading' | 'playing'
}

let audio: HTMLAudioElement | null = null
let snapshot: PlayerSnapshot = { id: null, status: 'idle' }
const listeners = new Set<() => void>()

function set(next: PlayerSnapshot) {
  snapshot = next
  listeners.forEach((l) => l())
}

function getAudio(): HTMLAudioElement {
  if (audio) return audio
  audio = new Audio()
  audio.preload = 'none'
  audio.addEventListener('ended', () => set({ id: null, status: 'idle' }))
  audio.addEventListener('playing', () => {
    if (snapshot.id) set({ id: snapshot.id, status: 'playing' })
  })
  audio.addEventListener('error', () => {
    if (!snapshot.id) return
    set({ id: null, status: 'idle' })
    toast.error('आवाज़ नहीं चल पाई · Could not play the audio', {
      description: 'लिखा हुआ संदेश ऊपर मौजूद है। · The written message is shown above.',
    })
  })
  return audio
}

export const audioPlayer = {
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },
  getSnapshot: () => snapshot,

  toggle(id: string, url: string) {
    const el = getAudio()
    if (snapshot.id === id && snapshot.status !== 'idle') {
      el.pause()
      set({ id: null, status: 'idle' })
      return
    }
    el.pause()
    el.src = url
    set({ id, status: 'loading' })
    el.play().catch((err: unknown) => {
      // AbortError = we switched to another clip before this one started: not a failure.
      if (err instanceof DOMException && err.name === 'AbortError') return
      if (snapshot.id === id) set({ id: null, status: 'idle' })
      if (err instanceof DOMException && err.name === 'NotAllowedError') return
      toast.error('आवाज़ नहीं चल पाई · Could not play the audio')
    })
  },

  /** Play this clip unless it is already playing (used to read new questions aloud). */
  play(id: string, url: string) {
    if (snapshot.id === id && snapshot.status !== 'idle') return
    this.toggle(id, url)
  },

  stop() {
    if (audio) {
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
    }
    set({ id: null, status: 'idle' })
  },
}

export function usePlayer(): PlayerSnapshot {
  return useSyncExternalStore(audioPlayer.subscribe, audioPlayer.getSnapshot)
}
