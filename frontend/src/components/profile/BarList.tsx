import type { ReactNode } from 'react'
import { ERRORS } from '../../lib/colors'

export interface Bar {
  label: string
  /** Sets the length of the bar. */
  value: number
  /** The value as it is printed at the tip of the bar. */
  text: string
  detail: string
  /** Something to do about it, beside the details. */
  action?: ReactNode
}

/** Horizontal bars on one baseline: the name and details above, the value at the tip. */
export default function BarList({ bars }: { bars: Bar[] }) {
  const longest = Math.max(...bars.map((bar) => bar.value), 0) || 1
  return (
    <ul className="space-y-3">
      {bars.map(({ label, value, text, detail, action }) => (
        <li key={label}>
          <p className="flex items-baseline justify-between gap-3 text-sm">
            <span>{label}</span>
            <span className="text-right text-ink-faint">
              {detail}
              {action && <> · {action}</>}
            </span>
          </p>
          <p className="mt-1 flex items-center gap-2">
            {/* Leaves room for the value beside the longest bar. */}
            <span className="flex-1">
              <span
                aria-hidden="true"
                className="block h-3 rounded-r"
                style={{ width: `${(value / longest) * 100}%`, minWidth: 2, backgroundColor: ERRORS }}
              />
            </span>
            <strong className="w-12 text-right text-sm tabular-nums">{text}</strong>
          </p>
        </li>
      ))}
    </ul>
  )
}
