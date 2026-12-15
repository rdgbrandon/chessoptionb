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
    <ul aria-label="Key moments" className="flex flex-wrap gap-1.5">
      {moments.map(({ ply, move_number, side, san, classification, best_san }) => (
        <li key={ply}>
          <button
            type="button"
            onClick={() => onSelect(ply)}
            title={best_san === san ? undefined : `Best was ${best_san}`}
            className="flex cursor-pointer items-center gap-1.5 rounded-md bg-black/15 py-1 pr-2.5 pl-1.5 hover:bg-raised-hover"
          >
            <ClassificationBadge classification={classification} />
            <span className="font-semibold" style={{ color: CLASSIFICATIONS[classification].ink }}>
              {moveLabel({ moveNumber: move_number, side, san })}
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}
