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

interface BoardProps {
  fen: string
  orientation: Side
  lastMove?: { from: string; to: string }
  /** Class of the last move, which colors its squares and adds a badge. */
  classification?: Classification
  /** The move to recommend with an arrow, in UCI notation. */
  bestMove?: string
}

const notation = { fontSize: 'clamp(10px, 1.5vw, 16px)', fontWeight: 600 }

/** Read-only board showing one position. */
export default function Board({ fen, orientation, lastMove, classification, bestMove }: BoardProps) {
  const color = classification ? CLASSIFICATIONS[classification].color : LAST_MOVE
  // An inset shadow tints the square without replacing its own color.
  const highlight = { boxShadow: `inset 0 0 0 100px ${color}80` }

  return (
    <div className="relative" data-testid="board" data-fen={fen} data-orientation={orientation} data-best-move={bestMove}>
      <Chessboard
        options={{
          id: 'review',
          position: fen,
          boardOrientation: orientation,
          pieces,
          allowDragging: false,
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
          squareStyles: lastMove ? { [lastMove.from]: highlight, [lastMove.to]: highlight } : {},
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
