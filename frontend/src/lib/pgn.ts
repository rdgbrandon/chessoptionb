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
  event: string | null
  date: string | null
  result: string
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
      fenAfter: move.after,
    })),
    white: { name: header('White') ?? 'White', rating: header('WhiteElo') },
    black: { name: header('Black') ?? 'Black', rating: header('BlackElo') },
    event: header('Event'),
    date: header('Date'),
    result: headers.Result ?? '*',
  }
}

/** The side `username` played, so the board can face them. Defaults to white. */
export function sideOf(game: ParsedGame, username: string): Side {
  return game.black.name.toLowerCase() === username.toLowerCase() ? 'black' : 'white'
}
