import type { KeyMoment } from '../api'
import { CLASSIFICATIONS } from '../lib/classification'
import { moveLabel } from '../lib/pgn'
import ClassificationBadge from './ClassificationBadge'

interface KeyMomentsProps {
  moments: KeyMoment[]
  onSelect: (ply: number) => void
}

/** The moves a summary is about. A click shows the position. */
export default function KeyMoments({ moments, onSelect }: KeyMomentsProps) {
  if (moments.length === 0) return <p className="text-ink-muted">No single move stands out in this game.</p>
  return (
    <ul aria-label="Key moments" className="space-y-1">
      {moments.map(({ ply, move_number, side, san, classification, best_san }) => (
        <li key={ply}>
          <button
            type="button"
            onClick={() => onSelect(ply)}
            className="flex w-full cursor-pointer items-center gap-2 rounded-md bg-black/15 px-2 py-1.5 text-left hover:bg-raised-hover"
          >
            <ClassificationBadge classification={classification} />
            <span className="font-semibold" style={{ color: CLASSIFICATIONS[classification].ink }}>
              {moveLabel({ moveNumber: move_number, side, san })}
            </span>
            {best_san !== san && <span className="ml-auto text-sm text-ink-muted">Best: {best_san}</span>}
          </button>
        </li>
      ))}
    </ul>
  )
}
