import type { ReactNode } from 'react'
import { useSpeaker } from '../hooks/useCoaches'
import CoachAvatar from './CoachAvatar'

interface CoachBubbleProps {
  /** Names the bubble for screen readers. */
  label: string
  children: ReactNode
  /** Buttons below the bubble, lined up with it. */
  actions?: ReactNode
}

/** The coach with a speech bubble. */
export default function CoachBubble({ label, children, actions }: CoachBubbleProps) {
  const coach = useSpeaker()
  return (
    <section aria-label={label} className="flex gap-3 px-3 pt-2 pb-3">
      <div className="w-10 shrink-0">
        <CoachAvatar avatar={coach.avatar} name={coach.name} />
        <p className="mt-1 text-center text-[9px] font-bold tracking-wider text-ink-faint" aria-hidden="true">
          COACH
        </p>
      </div>
      <div className="min-w-0 flex-1">
        <div className="relative rounded-xl bg-raised p-4 text-[15px] text-ink">
          <span className="absolute top-3 -left-1.5 size-3 rotate-45 bg-raised" aria-hidden="true" />
          {children}
        </div>
        {actions && <div className="mt-2 flex gap-2">{actions}</div>}
      </div>
    </section>
  )
}
