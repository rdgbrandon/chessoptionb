import { useState } from 'react'
import { ERRORS } from '../../lib/colors'

export interface MonthBar {
  /** Written like "2026-05". */
  month: string
  value: number
  games: number
}

const HEIGHT = 96

/** One bar per month. Months without games have no bar. */
export default function MonthChart({ title, bars }: { title: string; bars: MonthBar[] }) {
  const [hovered, setHovered] = useState<number | null>(null)
  const highest = Math.max(...bars.map(({ value }) => value), 0) || 1
  const shown = hovered === null ? undefined : bars[hovered]
  const spoken = bars.map(({ month, value }) => `${monthName(month)} ${value}`).join(', ')
  return (
    <figure>
      <figcaption className="flex items-baseline justify-between gap-3 text-sm">
        <span>{title}</span>
        <span className="text-right text-ink-faint">
          {shown ? (
            <>
              <strong className="text-ink">{shown.value}</strong> in {monthName(shown.month)} ({shown.games}{' '}
              {shown.games === 1 ? 'game' : 'games'})
            </>
          ) : (
            `Highest ${highest}`
          )}
        </span>
      </figcaption>
      <div
        role="img"
        aria-label={`${title}: ${spoken}.`}
        className="mt-2 flex items-end gap-0.5 border-b border-white/15"
        style={{ height: HEIGHT }}
        onMouseLeave={() => setHovered(null)}
      >
        {bars.map(({ month, value }, index) => (
          // The whole column reacts, not only the bar.
          <span key={month} className="flex h-full flex-1 items-end" onMouseEnter={() => setHovered(index)}>
            <span
              className="mx-auto block w-full max-w-10 rounded-t"
              style={{
                height: `${(value / highest) * 100}%`,
                minHeight: 2,
                backgroundColor: ERRORS,
                opacity: hovered === null || hovered === index ? 1 : 0.5,
              }}
            />
          </span>
        ))}
      </div>
      <p className="mt-1 flex justify-between text-xs text-ink-faint" aria-hidden="true">
        <span>{monthName(bars[0]!.month)}</span>
        {bars.length > 1 && <span>{monthName(bars.at(-1)!.month)}</span>}
      </p>
    </figure>
  )
}

function monthName(month: string): string {
  const [year, number] = month.split('-').map(Number)
  return new Date(year!, number! - 1).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
}
