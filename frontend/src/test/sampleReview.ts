import type { Classification, GameReview, MoveReview } from '../api'
import { parseGame } from '../lib/pgn'
import { SAMPLE_PGN } from './sampleGame'

/** A few hand-set reviews by ply; every other move of the sample game is simply "best". */
const NOTABLE: Record<number, [Classification, Partial<MoveReview>]> = {
  1: ['book', { best: { san: 'e4', uci: 'e2e4', line: ['e2e4'] } }],
  21: [
    'blunder',
    {
      best: { san: 'Be2', uci: 'f1e2', line: ['f1e2', 'b8d7'] },
      good_moves: ['f1e2', 'c5a3'],
      continuation: ['b6a4', 'c5a3'],
      evaluation: { cp: -240, mate: null, win_pct: 29.2 },
    },
  ],
  22: ['brilliant', { evaluation: { cp: -270, mate: null, win_pct: 27 } }],
  82: ['best', { evaluation: { cp: null, mate: 0, win_pct: 0 } }],
}

export const SAMPLE_REVIEW: GameReview = {
  start: { cp: 30, mate: null, win_pct: 52.8 },
  moves: parseGame(SAMPLE_PGN).moves.map((move) => {
    const [classification, changes] = NOTABLE[move.ply] ?? ['best', {}]
    return {
      ply: move.ply,
      classification: classification as Classification,
      evaluation: { cp: 0, mate: null, win_pct: 50 },
      ep_loss: 0,
      best: { san: move.san, uci: move.uci, line: [move.uci] },
      good_moves: [move.uci],
      continuation: [],
      ...changes,
    }
  }),
  accuracy: { white: 92.34, black: 98.01 },
}
