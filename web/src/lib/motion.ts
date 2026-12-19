import type { Transition } from 'motion/react'

/** Chat bubbles and small entrances: quick, no overshoot jitter. */
export const bubbleSpring: Transition = { type: 'spring', stiffness: 380, damping: 32 }

/** Input-area swaps. */
export const swapTransition: Transition = { duration: 0.18, ease: [0.2, 0, 0, 1] }

/** Result-card stagger (seconds). */
export const CARD_STAGGER = 0.06

/**
 * will-change only while an element is animating, never globally.
 * Usage: <m.div onAnimationStart={() => setWillChange(ref.current, true)}
 *               onAnimationComplete={() => setWillChange(ref.current, false)} />
 */
export function setWillChange(el: HTMLElement | null, on: boolean) {
  if (el) el.style.willChange = on ? 'transform, opacity' : 'auto'
}
