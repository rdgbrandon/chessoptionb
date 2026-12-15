import { useEffect, useRef } from 'react'
import type { GameMove } from '../lib/pgn'

interface MoveListProps {
  moves: GameMove[]
  currentPly: number
  onSelect: (ply: number) => void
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

export default function MoveList({ moves, currentPly, onSelect }: MoveListProps) {
  const listRef = useRef<HTMLOListElement>(null)

  // Keep the current move visible by scrolling the list only, never the page.
  useEffect(() => {
    const list = listRef.current
    if (!list) return
    const row = list.querySelector('[aria-current]')?.closest('li')
    if (!row) {
      list.scrollTop = 0
      return
    }
    const top = row.offsetTop - list.offsetTop
    if (top < list.scrollTop) {
      list.scrollTop = top
    } else if (top + row.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTop = top + row.offsetHeight - list.clientHeight
    }
  }, [currentPly])

  function cell(move: GameMove | undefined) {
    if (!move) return <span />
    const isCurrent = move.ply === currentPly
    return (
      <span>
        <button
          type="button"
          aria-current={isCurrent || undefined}
          onClick={() => onSelect(move.ply)}
          className={`-ml-2 cursor-pointer rounded px-2 py-0.5 font-semibold ${
            isCurrent ? 'bg-[#565552] text-white' : 'text-ink-muted hover:bg-raised-hover hover:text-white'
          }`}
        >
          {move.san}
        </button>
      </span>
    )
  }

  return (
    <ol ref={listRef} aria-label="Moves" className="min-h-0 flex-1 overflow-y-auto text-[15px]">
      {toRows(moves).map((row) => {
        const isCurrentRow = row.white?.ply === currentPly || row.black?.ply === currentPly
        return (
          <li
            key={row.moveNumber}
            className={`grid grid-cols-[3.75rem_6rem_1fr] items-center px-3 py-[5px] ${
              isCurrentRow ? 'bg-raised' : 'even:bg-white/[0.025]'
            }`}
          >
            <span className="font-semibold text-ink-faint">{row.moveNumber}.</span>
            {cell(row.white)}
            {cell(row.black)}
          </li>
        )
      })}
    </ol>
  )
}
