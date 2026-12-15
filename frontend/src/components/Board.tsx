import { useState } from 'react'
import { Chessboard } from 'react-chessboard'
import type { Classification } from '../api'
import { CLASSIFICATIONS } from '../lib/classification'
import type { Side } from '../lib/pgn'
import ClassificationBadge from './ClassificationBadge'
import { pieces } from './pieces'

const LIGHT = '#edeed6'
const DARK = '#7b955e'
const LAST_MOVE = '#ffee46'
const BEST_MOVE = '#4d8a1f'
const SELECTED = '#8ab8e3'

interface BoardProps {
  fen: string
  orientation: Side
  lastMove?: { from: string; to: string }
  /** Class of the last move, which colors its squares and adds a badge. */
  classification?: Classification
  /** The move to recommend with an arrow, in UCI notation. */
  bestMove?: string
  /** Lets the user move a piece, by dragging it or by clicking two squares. Returns whether the move is legal. */
  onMove?: (from: string, to: string) => boolean
}

const notation = { fontSize: 'clamp(10px, 1.5vw, 16px)', fontWeight: 600 }

/** Board showing one position. Read-only unless `onMove` is given. */
export default function Board({ fen, orientation, lastMove, classification, bestMove, onMove }: BoardProps) {
  const [selected, setSelected] = useState<string | null>(null)
  const color = classification ? CLASSIFICATIONS[classification].color : LAST_MOVE
  // An inset shadow tints the square without replacing its own color.
  const tint = (squareColor: string) => ({ boxShadow: `inset 0 0 0 100px ${squareColor}80` })
  const squareStyles = {
    ...(lastMove && { [lastMove.from]: tint(color), [lastMove.to]: tint(color) }),
    ...(onMove && selected && { [selected]: tint(SELECTED) }),
  }

  function clickSquare(square: string, hasPiece: boolean) {
    if (!onMove) return
    const moved = selected !== null && onMove(selected, square)
    setSelected(moved || selected === square || !hasPiece ? null : square)
  }

  return (
    <div className="relative" data-testid="board" data-fen={fen} data-orientation={orientation} data-best-move={bestMove}>
      <Chessboard
        options={{
          id: 'review',
          position: fen,
          boardOrientation: orientation,
          pieces,
          allowDragging: Boolean(onMove),
          onPieceDrop: ({ sourceSquare, targetSquare }) => {
            setSelected(null)
            return Boolean(targetSquare && onMove?.(sourceSquare, targetSquare))
          },
          onSquareClick: ({ piece, square }) => clickSquare(square, piece !== null),
          allowDrawingArrows: false,
          animationDurationInMs: 180,
          arrows: bestMove
            ? [{ startSquare: bestMove.slice(0, 2), endSquare: bestMove.slice(2, 4), color: BEST_MOVE }]
            : [],
          boardStyle: { borderRadius: 4, overflow: 'hidden' },
          lightSquareStyle: { backgroundColor: LIGHT },
          darkSquareStyle: { backgroundColor: DARK },
          lightSquareNotationStyle: { color: DARK },
          darkSquareNotationStyle: { color: LIGHT },
          numericNotationStyle: { ...notation, position: 'absolute', top: '4%', left: '6%' },
          alphaNotationStyle: { ...notation, position: 'absolute', bottom: '2%', right: '6%' },
          squareStyles,
        }}
      />
      {lastMove && classification && (
        <span className="pointer-events-none absolute z-10 w-[4.6%]" style={cornerOf(lastMove.to, orientation)}>
          <ClassificationBadge classification={classification} className="block w-full drop-shadow" />
        </span>
      )}
    </div>
  )
}

/** Position of a badge centered on the top right corner of a square, kept inside the board. */
function cornerOf(square: string, orientation: Side) {
  const file = square.charCodeAt(0) - 'a'.charCodeAt(0)
  const rank = Number(square[1]) - 1
  const column = orientation === 'white' ? file : 7 - file
  const row = orientation === 'white' ? 7 - rank : rank
  return {
    left: `${Math.min((column + 1) * 12.5 - 2.3, 95.4)}%`,
    top: `${Math.max(row * 12.5 - 2.3, 0)}%`,
  }
}
