import type { ReactNode } from 'react'

interface SectionProps {
  title: string
  /** One line about what the numbers mean. */
  note?: string
  children: ReactNode
  className?: string
}

/** One card of the profile page. */
export default function Section({ title, note, children, className = '' }: SectionProps) {
  return (
    <section aria-label={title} className={`rounded-lg bg-panel p-4 ${className}`}>
      <h2 className="font-bold">{title}</h2>
      {note && <p className="mt-0.5 text-sm text-ink-faint">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  )
}
