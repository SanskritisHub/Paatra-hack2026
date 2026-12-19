import {
  CircleCheckIcon,
  InfoIcon,
  Loader2Icon,
  OctagonXIcon,
  TriangleAlertIcon,
} from "lucide-react"
import { Toaster as Sonner, type ToasterProps } from "sonner"

/** Theme comes from the app's own preference (passed as `theme`), not next-themes. */
const Toaster = ({ ...props }: ToasterProps) => {
  return (
    <Sonner
      className="toaster group"
      icons={{
        success: <CircleCheckIcon className="size-5" aria-hidden="true" />,
        info: <InfoIcon className="size-5" aria-hidden="true" />,
        warning: <TriangleAlertIcon className="size-5" aria-hidden="true" />,
        error: <OctagonXIcon className="size-5 text-danger-text" aria-hidden="true" />,
        loading: <Loader2Icon className="size-5 animate-spin" aria-hidden="true" />,
      }}
      toastOptions={{
        classNames: {
          toast: "!font-sans !text-base !gap-x-3 !gap-y-2 !border-input !flex-wrap !items-start",
          content: "!basis-[calc(100%-2.5rem)] !grow",
          icon: "!mt-1",
          title: "!text-base !font-semibold !leading-[1.6]",
          // Sonner hard-codes grey descriptions; keep them on the palette.
          description: "!text-popover-foreground !text-sm !leading-[1.6]",
          actionButton:
            "!h-auto !min-h-10 !px-3 !ml-8 !text-sm !font-semibold !bg-primary !text-primary-foreground !rounded-md",
          closeButton: "!bg-popover !text-popover-foreground !border-input",
        },
      }}
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--input)",
          "--border-radius": "var(--radius)",
          "--width": "min(440px, calc(100vw - 2rem))",
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
