import { Chessboard } from 'react-chessboard'
import type { Side } from '../lib/pgn'
import { pieces } from './pieces'

const LIGHT = '#edeed6'
const DARK = '#7b955e'
const LAST_MOVE = 'rgba(255, 238, 70, 0.5)'

interface BoardProps {
  fen: string
  orientation: Side
  lastMove?: { from: string; to: string }
}

const notation = { fontSize: 'clamp(10px, 1.5vw, 16px)', fontWeight: 600 }

/** Read-only board showing one position. */
export default function Board({ fen, orientation, lastMove }: BoardProps) {
  // An inset shadow tints the square without replacing its own color.
  const highlight = { boxShadow: `inset 0 0 0 100px ${LAST_MOVE}` }

  return (
    <div data-testid="board" data-fen={fen} data-orientation={orientation}>
      <Chessboard
        options={{
          id: 'review',
          position: fen,
          boardOrientation: orientation,
          pieces,
          allowDragging: false,
          animationDurationInMs: 180,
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
    </div>
  )
}
