import { useEffect, useState } from 'react'
import { findMove, playLine, type LineMove } from '../lib/pgn'

const STEP_MS = 800

/** What the board shows instead of the game: an engine line, or the user's search for a better move. */
export type BoardView =
  | { kind: 'line'; title: string; startFen: string; moves: LineMove[]; shown: number; playing: boolean }
  | { kind: 'retry'; fen: string; attempt?: LineMove & { uci: string } }

export interface BoardViewControls {
  view: BoardView | null
  /** Play a line, given in UCI notation, move by move. */
  playFrom: (fen: string, line: string[], title: string) => void
  /** Stop at one move of the line. */
  showStep: (shown: number) => void
  startRetry: (fen: string) => void
  /** Try a move, in the position of the retry or else in `fen`. Returns whether it is legal. */
  tryMove: (from: string, to: string, fen?: string) => boolean
  close: () => void
}

/** Every move of the game starts with a clean board: leaving the move at `ply` ends the view. */
export function useBoardView(ply: number): BoardViewControls {
  const [view, setView] = useState<BoardView | null>(null)
  const [viewPly, setViewPly] = useState(ply)
  if (viewPly !== ply) {
    setViewPly(ply)
    setView(null)
  }

  useEffect(() => {
    if (view?.kind !== 'line' || !view.playing || view.shown === view.moves.length) return
    const timer = setTimeout(() => setView({ ...view, shown: view.shown + 1 }), STEP_MS)
    return () => clearTimeout(timer)
  }, [view])

  return {
    view,
    playFrom: (fen, line, title) =>
      setView({ kind: 'line', title, startFen: fen, moves: playLine(fen, line), shown: 0, playing: true }),
    showStep: (shown) => view?.kind === 'line' && setView({ ...view, shown, playing: false }),
    startRetry: (fen) => setView({ kind: 'retry', fen }),
    tryMove: (from, to, fen) => {
      const start = view?.kind === 'retry' && !view.attempt ? view.fen : view ? undefined : fen
      const move = start ? findMove(start, from, to) : null
      if (start && move) setView({ kind: 'retry', fen: start, attempt: move })
      return move !== null
    },
    close: () => setView(null),
  }
}

/** The position to show and the move that led to it. */
export function positionOf(view: BoardView): { fen: string; lastMove?: LineMove } {
  const lastMove = view.kind === 'line' ? view.moves[view.shown - 1] : view.attempt
  return { fen: lastMove?.fenAfter ?? (view.kind === 'line' ? view.startFen : view.fen), lastMove }
}
