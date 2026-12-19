import { useEffect, useRef } from 'react'
import { FlaskConical, Moon, Sun, Telescope, Volume2, VolumeX } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Switch } from '@/components/ui/switch'
import { Toggle } from '@/components/ui/toggle'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { Bi } from '@/components/bi'
import { DeleteDataDialog } from '@/components/delete-data-dialog'
import type { TextSizeIndex } from '@/theme/apply'
import type { ThemeMode } from '@/theme/palette'

interface Props {
  mode: ThemeMode
  onModeChange: (m: ThemeMode) => void
  textSize: TextSizeIndex
  onTextSizeChange: (s: TextSizeIndex) => void
  showDebug: boolean
  onShowDebugChange: (v: boolean) => void
  readAloud: boolean
  onReadAloudChange: (v: boolean) => void
  onDelete: () => Promise<boolean>
  deleting: boolean
  mock: boolean
}

const SIZES: { value: TextSizeIndex; label: string; aria: string; cls: string }[] = [
  { value: 0, label: 'A', aria: 'A: सामान्य अक्षर · Normal text', cls: 'text-sm' },
  { value: 1, label: 'A+', aria: 'A+: बड़े अक्षर · Large text', cls: 'text-base' },
  { value: 2, label: 'A++', aria: 'A++: सबसे बड़े अक्षर · Largest text', cls: 'text-lg' },
]

export function TopBar(props: Props) {
  const ref = useRef<HTMLElement>(null)

  // Publish the header height so sticky panels and scroll targets can sit below it.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    // On phones the header scrolls away (it wraps to 3 rows), so nothing sits under it.
    const set = () =>
      document.documentElement.style.setProperty(
        '--header-h',
        getComputedStyle(el).position === 'sticky' ? `${el.offsetHeight}px` : '0px',
      )
    set()
    const ro = new ResizeObserver(set)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const dark = props.mode === 'dark'

  return (
    <header ref={ref} className="top-0 z-40 border-b border-border bg-background sm:sticky">
      <div className="mx-auto flex max-w-[1280px] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2">
        <div className="mr-auto flex items-center gap-2">
          <span
            aria-hidden="true"
            className="grid size-9 place-items-center rounded-lg bg-primary font-hindi text-lg font-bold text-primary-foreground"
          >
            पा
          </span>
          <span className="text-xl font-bold tracking-tight">
            पात्र <span aria-hidden="true">·</span> <span lang="en">Paatra</span>
          </span>
          {props.mock && (
            <Badge variant="outline" className="ml-1 gap-1 border-input text-foreground">
              <FlaskConical aria-hidden="true" />
              <Bi hi="डेमो" en="Mock" />
            </Badge>
          )}
        </div>

        <nav aria-label="सेटिंग · Settings" className="flex flex-wrap items-center gap-x-3 gap-y-2">
          {/* Light / dark: the whole label row is clickable, so the target is well over 44px. */}
          <label
            htmlFor="theme-switch"
            className="flex min-h-11 cursor-pointer items-center gap-2 rounded-md px-2 hover:bg-accent hover:text-accent-foreground"
          >
            <Sun aria-hidden="true" className="size-5" />
            <Switch
              id="theme-switch"
              checked={dark}
              onCheckedChange={(v) => props.onModeChange(v ? 'dark' : 'light')}
              aria-label="डार्क मोड · Dark mode"
            />
            <Moon aria-hidden="true" className="size-5" />
            <span className="hidden text-sm 2xl:inline">{dark ? 'डार्क · Dark' : 'लाइट · Light'}</span>
          </label>

          <ToggleGroup
            type="single"
            variant="outline"
            value={String(props.textSize)}
            onValueChange={(v) => v && props.onTextSizeChange(Number(v) as TextSizeIndex)}
            aria-label="अक्षर का आकार · Text size"
          >
            {SIZES.map((s) => (
              <ToggleGroupItem
                key={s.value}
                value={String(s.value)}
                aria-label={s.aria}
                title={s.aria}
                className={`min-h-11 min-w-11 font-semibold ${s.cls}`}
              >
                <span lang="en">{s.label}</span>
              </ToggleGroupItem>
            ))}
          </ToggleGroup>

          <Toggle
            variant="outline"
            pressed={props.readAloud}
            onPressedChange={props.onReadAloudChange}
            aria-label="सवाल पढ़कर सुनाएँ · Read questions aloud"
            title="सवाल पढ़कर सुनाएँ · Read questions aloud"
            className="min-h-11 gap-2 px-3"
          >
            {props.readAloud ? <Volume2 aria-hidden="true" className="size-5" /> : <VolumeX aria-hidden="true" className="size-5" />}
            <span className="hidden md:inline">
              पढ़कर सुनाएँ · <span lang="en">Read aloud</span>
            </span>
          </Toggle>

          <Toggle
            variant="outline"
            pressed={props.showDebug}
            onPressedChange={props.onShowDebugChange}
            className="min-h-11 gap-2 px-3"
            aria-label="पर्दे के पीछे · Behind the scenes"
          >
            <Telescope aria-hidden="true" className="size-5" />
            <span className="hidden md:inline">
              पर्दे के पीछे · <span lang="en">Behind the scenes</span>
            </span>
          </Toggle>

          <DeleteDataDialog onConfirm={props.onDelete} deleting={props.deleting} />
        </nav>
      </div>
    </header>
  )
}
