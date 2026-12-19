import { useEffect, useRef } from 'react'
import { domAnimation, LazyMotion, MotionConfig, useReducedMotion } from 'motion/react'
import { RotateCcw, Undo2 } from 'lucide-react'
import { Bi } from '@/components/bi'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { Toaster } from '@/components/ui/sonner'
import { MessageList } from '@/components/chat/message-list'
import { DebugPanel } from '@/components/debug/debug-panel'
import { DocumentsPanel } from '@/components/documents/documents-panel'
import { InputArea } from '@/components/input/input-area'
import { ResultsView } from '@/components/results/results-view'
import { TopBar } from '@/components/top-bar'
import { useMediaQuery } from '@/hooks/use-media-query'
import { audioPlayer } from '@/lib/audio-player'
import { usePaatra } from '@/hooks/use-paatra'
import { usePreferences } from '@/hooks/use-preferences'
import { isMock } from '@/lib/api'
import type { Progress as ProgressInfo } from '@/lib/api-types'

function ProgressIndicator({ progress }: { progress: ProgressInfo }) {
  const n = progress.remaining_estimate
  const total = progress.asked + n
  const pct = total > 0 ? Math.round((progress.asked / total) * 100) : 0
  return (
    <div className="flex flex-col gap-1.5">
      <Progress value={pct} aria-label="प्रगति · Progress" className="h-1.5 bg-muted" />
      <p aria-live="polite" className="text-sm font-medium text-muted-foreground">
        {n === 0 ? (
          <>
            बस आखिरी कदम · <span lang="en">Almost done</span>
          </>
        ) : (
          <>
            बस {n} सवाल और · <span lang="en">{n} more {n === 1 ? 'question' : 'questions'}</span>
          </>
        )}
      </p>
    </div>
  )
}

function BootSkeleton() {
  return (
    <div className="flex flex-col gap-3" aria-hidden="true">
      <div className="flex items-end gap-2">
        <Skeleton className="size-8 rounded-full bg-muted" />
        <Skeleton className="h-20 w-4/5 rounded-2xl bg-muted" />
      </div>
      <div className="flex items-end gap-2">
        <Skeleton className="size-8 rounded-full bg-muted" />
        <Skeleton className="h-14 w-3/5 rounded-2xl bg-muted" />
      </div>
    </div>
  )
}

export default function App() {
  const prefs = usePreferences()
  const { conv, pending, send, back, sendVoice, previewVoice, deleteData, retryStart, documents } = usePaatra()
  const isWide = useMediaQuery('(min-width: 1100px)')
  const reduceMotion = useReducedMotion()
  const resultsHeadingRef = useRef<HTMLHeadingElement>(null)
  const typingAnchorRef = useRef<HTMLDivElement>(null)
  const hadResults = useRef(false)

  const behavior: ScrollBehavior = reduceMotion ? 'auto' : 'smooth'

  // Bring the newest bot message into view (top of viewport, below the sticky header).
  useEffect(() => {
    if (!conv.scrollTargetId) return
    document.getElementById(`msg-${conv.scrollTargetId}`)?.scrollIntoView({ behavior, block: 'start' })
  }, [conv.scrollTargetId, behavior])

  // Keep the typing indicator visible while we wait.
  useEffect(() => {
    if (pending === 'turn' || pending === 'voice') {
      typingAnchorRef.current?.scrollIntoView({ behavior, block: 'nearest' })
    }
  }, [pending, behavior])

  // When results first appear, move focus to their heading (screen readers start there).
  useEffect(() => {
    if (conv.results && !hadResults.current) {
      hadResults.current = true
      resultsHeadingRef.current?.focus({ preventScroll: true })
    }
    if (!conv.results) hadResults.current = false
  }, [conv.results])

  const lastBot = [...conv.messages].reverse().find((m) => m.role === 'bot')
  const hasAnswered = conv.messages.some((m) => m.role === 'user')

  // Read each new question aloud, once the person has tapped something (browsers allow sound only after
  // a tap). Messages already on screen when the page opens are not replayed.
  const spokenRef = useRef<string | null | undefined>(undefined)
  const lastAudio = [...conv.messages].reverse().find((m) => m.role === 'bot' && m.audio_url)
  useEffect(() => {
    if (spokenRef.current === undefined) {
      if (conv.status !== 'booting') spokenRef.current = lastAudio?.id ?? null
      return
    }
    if (!lastAudio?.audio_url || lastAudio.id === spokenRef.current) return
    spokenRef.current = lastAudio.id
    if (prefs.readAloud && hasAnswered) audioPlayer.play(lastAudio.id, lastAudio.audio_url)
  }, [lastAudio?.id, lastAudio?.audio_url, prefs.readAloud, hasAnswered, conv.status])
  const showProgress =
    conv.progress && conv.input.kind !== 'none' && (conv.state === 'AWAIT_CONSENT' || conv.state === 'PROFILING')
  const typing = pending === 'voice' ? 'voice' : pending === 'turn' ? 'text' : 'none'

  const debugPanel = <DebugPanel debug={conv.debug} lastRequestId={conv.lastRequestId} mock={isMock} />

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-3 focus:text-primary-foreground"
        >
          मुख्य भाग पर जाएँ · <span lang="en">Skip to main content</span>
        </a>

        <TopBar
          mode={prefs.mode}
          onModeChange={prefs.setMode}
          textSize={prefs.textSize}
          onTextSizeChange={prefs.setTextSize}
          showDebug={prefs.showDebug}
          onShowDebugChange={prefs.setShowDebug}
          readAloud={prefs.readAloud}
          onReadAloudChange={(v) => {
            prefs.setReadAloud(v)
            if (!v) audioPlayer.stop()
          }}
          onDelete={deleteData}
          deleting={pending === 'delete'}
          mock={isMock}
        />

        {/* Screen-reader announcer for new bot messages. */}
        <div aria-live="polite" aria-atomic="true" className="sr-only">
          {conv.announcement}
        </div>

        <div className="mx-auto flex w-full max-w-[1280px] justify-center gap-8 px-4">
          <main id="main" tabIndex={-1} className="flex w-full max-w-[680px] min-w-0 flex-col gap-6 pt-6 pb-24">
            <h1 className="sr-only">
              पात्र: सरकारी योजनाओं की पात्रता जाँच ·{' '}
              <span lang="en">Paatra: check which government schemes your family may get</span>
            </h1>

            {conv.status === 'booting' && conv.messages.length === 0 ? (
              <BootSkeleton />
            ) : (
              <MessageList messages={conv.messages} typing={typing} />
            )}
            <div ref={typingAnchorRef} aria-hidden="true" className="scroll-mb-40" />

            {conv.status === 'boot-error' && (
              <div className="flex flex-col items-start gap-3 rounded-xl border-2 border-input bg-card p-5 text-card-foreground">
                <p className="font-semibold">
                  पात्र से जुड़ नहीं पाए · <span lang="en">Could not reach Paatra</span>
                </p>
                <p className="text-muted-foreground">
                  इंटरनेट जाँचें और फिर कोशिश करें। · <span lang="en">Check your connection and try again.</span>
                </p>
                <Button onClick={() => void retryStart()}>
                  <RotateCcw aria-hidden="true" className="size-4" />
                  <Bi hi="फिर कोशिश करें" en="Try again" />
                </Button>
              </div>
            )}

            {conv.results && <ResultsView ref={resultsHeadingRef} results={conv.results} />}

            {conv.results && conv.documents && (
              <DocumentsPanel
                documents={conv.documents}
                check={conv.documentCheck}
                busy={pending !== 'idle'}
                working={pending === 'document'}
                onAcceptNotice={documents.acceptNotice}
                onUpload={documents.upload}
                onRemove={documents.remove}
                onUseAge={documents.useAge}
              />
            )}

            {conv.results && conv.canUndo && (
              <div className="flex flex-col items-start gap-2 rounded-xl border-2 border-input bg-card p-4 text-card-foreground">
                <p className="font-medium">
                  <Bi hi="कोई जवाब गलत दे दिया?" en="Gave a wrong answer?" />
                </p>
                <Button type="button" variant="outline" onClick={() => void back()} disabled={pending !== 'idle'}>
                  <Undo2 aria-hidden="true" className="size-4" />
                  <Bi hi="पिछला जवाब बदलें" en="Change last answer" />
                </Button>
              </div>
            )}

            {showProgress && conv.progress && <ProgressIndicator progress={conv.progress} />}

            <InputArea
              input={conv.input}
              questionKey={conv.questionKey}
              questionText={lastBot?.text_hi ?? ''}
              pending={pending}
              onSend={send}
              onVoice={sendVoice}
              onPreviewVoice={previewVoice}
              autoFocus={hasAnswered}
              canUndo={conv.canUndo && conv.state === 'PROFILING'}
              onBack={back}
            />
          </main>

          {prefs.showDebug && isWide && (
            <aside
              aria-labelledby="debug-heading"
              className="sticky top-[var(--header-h,4rem)] max-h-[calc(100dvh-var(--header-h,4rem))] w-[440px] shrink-0 self-start overflow-y-auto py-6"
            >
              <h2 id="debug-heading" className="mb-3 text-lg font-bold">
                पर्दे के पीछे · <span lang="en">Behind the scenes</span>
              </h2>
              {debugPanel}
            </aside>
          )}
        </div>

        {!isWide && (
          <Sheet open={prefs.showDebug} onOpenChange={prefs.setShowDebug}>
            <SheetContent side="right" className="w-full overflow-y-auto bg-background sm:max-w-md">
              <SheetHeader className="pr-14">
                <SheetTitle className="text-lg">
                  पर्दे के पीछे · <span lang="en">Behind the scenes</span>
                </SheetTitle>
                <SheetDescription className="sr-only">
                  Planner decisions, request log and cost for this session.
                </SheetDescription>
              </SheetHeader>
              <div className="px-4 pb-6">{debugPanel}</div>
            </SheetContent>
          </Sheet>
        )}

        <Toaster theme={prefs.mode} position="bottom-center" closeButton />
      </MotionConfig>
    </LazyMotion>
  )
}
