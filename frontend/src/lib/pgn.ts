import { Chess } from 'chess.js'

export type Side = 'white' | 'black'

export interface GameMove {
  /** 1-based half-move index; ply 0 is the starting position. */
  ply: number
  moveNumber: number
  side: Side
  san: string
  from: string
  to: string
  /** The move in UCI notation, such as "e7e8q". */
  uci: string
  fenAfter: string
}

export interface Player {
  name: string
  rating: string | null
}

export interface ParsedGame {
  startFen: string
  moves: GameMove[]
  white: Player
  black: Player
}

/** Parse a PGN into positions the board can step through. Throws on an invalid PGN. */
export function parseGame(pgn: string): ParsedGame {
  const chess = new Chess()
  chess.loadPgn(pgn)

  const headers = chess.getHeaders()
  const header = (name: string) => {
    const value = headers[name]
    return value && !/^[?.]+$/.test(value) ? value : null
  }
  const history = chess.history({ verbose: true })

  return {
    startFen: history[0]?.before ?? chess.fen(),
    moves: history.map((move, index) => ({
      ply: index + 1,
      moveNumber: Number(move.before.split(' ')[5]),
      side: move.color === 'w' ? 'white' : 'black',
      san: move.san,
      from: move.from,
      to: move.to,
      uci: move.lan,
      fenAfter: move.after,
    })),
    white: { name: header('White') ?? 'White', rating: header('WhiteElo') },
    black: { name: header('Black') ?? 'Black', rating: header('BlackElo') },
  }
}

export interface LineMove {
  san: string
  from: string
  to: string
  fenAfter: string
}

/** The moves of an engine line, given in UCI notation, with the position after each. */
export function playLine(fen: string, line: string[]): LineMove[] {
  const chess = new Chess(fen)
  return line.map((uci) => {
    const { san, from, to, after } = chess.move(uci)
    return { san, from, to, fenAfter: after }
  })
}

/** The move from one square to another, or null if it is not legal. A pawn becomes a queen. */
export function findMove(fen: string, from: string, to: string): (LineMove & { uci: string }) | null {
  const move = new Chess(fen)
    .moves({ verbose: true })
    .find((legal) => legal.from === from && legal.to === to && (!legal.promotion || legal.promotion === 'q'))
  return move ? { san: move.san, from, to, uci: move.lan, fenAfter: move.after } : null
}

/** "12. Nf3" or "12… Nf6". */
export function moveLabel({ moveNumber, side, san }: Pick<GameMove, 'moveNumber' | 'side' | 'san'>): string {
  return `${moveNumber}${side === 'white' ? '.' : '…'} ${san}`
}

/** The side `username` played, so the board can face them. Defaults to white. */
export function sideOf(game: ParsedGame, username: string): Side {
  return game.black.name.toLowerCase() === username.toLowerCase() ? 'black' : 'white'
}
