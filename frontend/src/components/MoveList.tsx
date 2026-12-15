import { useEffect, useRef, type ReactNode } from 'react'
import type { MoveReview } from '../api'
import { CLASSIFICATIONS } from '../lib/classification'
import type { GameMove } from '../lib/pgn'
import ClassificationBadge from './ClassificationBadge'

interface MoveListProps {
  moves: GameMove[]
  currentPly: number
  onSelect: (ply: number) => void
  /** One review per move, once the analysis is done. */
  reviews?: MoveReview[]
  /** Shown below the row of the current move. */
  detail?: ReactNode
  /** Shown above the first move. */
  intro?: ReactNode
}

interface Row {
  moveNumber: number
  white?: GameMove
  black?: GameMove
}

function toRows(moves: GameMove[]): Row[] {
  const rows: Row[] = []
  for (const move of moves) {
    let row = rows.at(-1)
    if (row?.moveNumber !== move.moveNumber) {
      row = { moveNumber: move.moveNumber }
      rows.push(row)
    }
    row[move.side] = move
  }
  return rows
}

/** Scroll the list, never the page, until the row is visible. A row that does not fit starts at the top. */
function reveal(list: HTMLElement, row: HTMLElement) {
  const top = row.offsetTop - list.offsetTop
  const bottom = top + row.offsetHeight
  if (top < list.scrollTop || row.offsetHeight > list.clientHeight) list.scrollTop = top
  else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight
}

export default function MoveList({ moves, currentPly, onSelect, reviews, detail, intro }: MoveListProps) {
  const listRef = useRef<HTMLDivElement>(null)

  // Keep the current move and its detail visible, also while the coach's explanation grows.
  useEffect(() => {
    const list = listRef.current
    if (!list) return
    const row = list.querySelector('ol [aria-current]')?.closest<HTMLElement>('[data-row]')
    if (!row) {
      list.scrollTop = 0
      return
    }
    const observer = new ResizeObserver(() => reveal(list, row))
    observer.observe(row)
    return () => observer.disconnect()
  }, [currentPly])

  function cell(move: GameMove | undefined) {
    if (!move) return <span />
    const isCurrent = move.ply === currentPly
    const classification = reviews?.[move.ply - 1]?.classification
    const notable = classification && CLASSIFICATIONS[classification].notable ? classification : undefined
    return (
      <span className="flex items-center gap-3">
        <span className="w-5">{notable && <ClassificationBadge classification={notable} className="block size-5" />}</span>
        <button
          type="button"
          aria-current={isCurrent || undefined}
          onClick={() => onSelect(move.ply)}
          className={`-ml-2 cursor-pointer rounded px-2 py-0.5 font-semibold ${
            isCurrent ? 'bg-[#565552] text-white' : 'text-ink-muted hover:bg-raised-hover hover:text-white'
          }`}
          style={notable && { color: CLASSIFICATIONS[notable].ink }}
        >
          {move.san}
        </button>
      </span>
    )
  }

  return (
    <div ref={listRef} className="min-h-0 flex-1 overflow-y-auto text-[15px]">
      {intro}
      <ol aria-label="Moves">
        {toRows(moves).map((row) => {
          const isCurrentRow = row.white?.ply === currentPly || row.black?.ply === currentPly
          return (
            <li key={row.moveNumber} data-row className="even:bg-white/[0.025]">
              <div
                className={`grid grid-cols-[2.75rem_8.5rem_1fr] items-center px-3 py-[5px] ${isCurrentRow ? 'bg-raised/70' : ''}`}
              >
                <span className="font-semibold text-ink-faint">{row.moveNumber}.</span>
                {cell(row.white)}
                {cell(row.black)}
              </div>
              {isCurrentRow && detail}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
