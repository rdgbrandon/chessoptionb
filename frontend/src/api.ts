import type { Side } from './lib/pgn'

export type { Side }

export interface PlayerSummary {
  username: string
  avatar: string | null
  ratings: Record<string, number>
}

export interface GameListItem {
  id: string
  side: Side
  rating: number
  opponent: string
  opponent_rating: number
  outcome: 'win' | 'loss' | 'draw'
  reason: string
  time_class: string
  time_control: string
  end_time: number
  opening: string | null
}

export interface GameDetail {
  id: string
  url: string
  pgn: string
  time_class: string
  time_control: string
  end_time: number
  opening: string | null
}

/** What this installation can do beyond the basics. */
export interface Features {
  human_model: boolean
}

/** What players of the mover's level would play, according to Maia-3. Shares go from 0 to 1. */
export interface HumanMove {
  /** The mover's rating on Chess.com, and the Lichess blitz rating that Maia-3 was given for it. */
  rating: number
  rating_used: number
  played_prob: number
  top_san: string
  top_uci: string
  top_prob: number
  /** Nothing explains an unusual move, so it comes without squares. */
  is_unusual: boolean
  /** How much the piece on each square speaks for the played move, compared with the strongest one (1). */
  heat: Record<string, number>
  top_squares: string[]
}

const BACKEND_DOWN = 'The backend is not responding. Start it with “make dev”, then try again.'

/** GET a JSON resource. Rejects with an Error whose message can be shown to the user. */
export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, { signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Error(BACKEND_DOWN)
  }
  if (response.ok) return response.json()
  throw await failure(response)
}

export const playerUrl = (username: string) => `/api/players/${encodeURIComponent(username)}`
export const playerGamesUrl = (username: string) => `${playerUrl(username)}/games`
export const gameUrl = (id: string) => `/api/games/${encodeURIComponent(id)}`
export const humanMoveUrl = (gameId: string, ply: number) => `${gameUrl(gameId)}/moves/${ply}/human`
export const FEATURES_URL = '/api/features'

export type Classification =
  | 'brilliant'
  | 'great'
  | 'best'
  | 'excellent'
  | 'good'
  | 'book'
  | 'forced'
  | 'inaccuracy'
  | 'mistake'
  | 'miss'
  | 'blunder'

/** Always from white's point of view. Exactly one of `cp` and `mate` is set. */
export interface Evaluation {
  cp: number | null
  mate: number | null
  win_pct: number
}

export interface MoveReview {
  ply: number
  classification: Classification
  evaluation: Evaluation
  ep_loss: number
  /** `line` is the engine's line in UCI notation, starting with this move. */
  best: { san: string; uci: string; line: string[] }
  /** Moves in UCI notation that are practically as good as the best one. */
  good_moves: string[]
  /** The engine's best play for both sides after the played move, in UCI notation. */
  continuation: string[]
}

export interface GameReview {
  start: Evaluation
  moves: MoveReview[]
  accuracy: Record<Side, number | null>
}

export type AnalysisEvent =
  | { name: 'progress'; data: { done: number; total: number } }
  | { name: 'review'; data: GameReview }
  | { name: 'error'; data: { detail: string } }

/** Analyze a game. Yields progress and ends with one `review` or `error` event. */
export const analyzeGame = (id: string, signal: AbortSignal) =>
  postForEvents<AnalysisEvent>(`${gameUrl(id)}/analyze`, undefined, signal)

/** One of the costliest or strongest moves of the user. */
export interface KeyMoment {
  ply: number
  move_number: number
  side: Side
  san: string
  classification: Classification
  best_san: string
}

export interface ChatTurn {
  role: 'user' | 'assistant'
  content: string
}

/**
 * `text` adds a checked sentence, `reset` discards the text so far, `lookup` means that the coach asks the engine.
 * The last event is `done` or `error`.
 */
export type CoachEvent =
  | { name: 'moments'; data: KeyMoment[] }
  | { name: 'text'; data: { text: string } }
  | { name: 'reset' | 'done'; data: object }
  | { name: 'lookup'; data: { tool: string } }
  | { name: 'error'; data: { detail: string } }

/** What to ask the coach. `side` is the side of the user. */
export type CoachRequest =
  | { path: 'summary'; body: { side: Side } }
  | { path: `moves/${number}/explain`; body: { side: Side } }
  | { path: 'chat'; body: { side: Side; ply: number; turns: ChatTurn[] } }

export const askCoach = (gameId: string, { path, body }: CoachRequest, signal: AbortSignal) =>
  postForEvents<CoachEvent>(`${gameUrl(gameId)}/${path}`, body, signal)

export type Phase = 'opening' | 'middlegame' | 'endgame'

export interface Results {
  games: number
  wins: number
  draws: number
  losses: number
  /** Wins plus half the draws. */
  score_pct: number
  accuracy: number | null
}

/** Forced moves do not count. */
export interface MoveStats {
  moves: number
  errors: number
  blunders: number
  error_pct: number
  blunder_pct: number
  accuracy: number | null
}

export type Weakness =
  | 'hanging_piece'
  | 'ignored_threat'
  | 'missed_free_piece'
  | 'allowed_fork'
  | 'missed_fork'
  | 'allowed_pin'
  | 'back_rank'
  | 'allowed_mate'
  | 'missed_mate'
  | 'lost_material'
  | 'missed_material'

/** The rating after each game of one time class, oldest first. */
export interface RatingTrend {
  time_class: string
  points: { end_time: number; rating: number }[]
  change: number
}

/** A player's latest games in numbers. */
export interface PlayerProfile {
  username: string
  first_game: number
  last_game: number
  results: Results
  moves: MoveStats
  /** Errors with at least one of the `weaknesses`. */
  errors_explained: number
  blunders_per_game: number
  by_color: (Results & { name: Side })[]
  by_time_class: (Results & { name: string })[]
  by_opening: (Results & { name: string; side: Side })[]
  by_phase: (MoveStats & { phase: Phase })[]
  /** Moves with under 10% of the clock left, and all others. Null if there were none. */
  clock: { low: MoveStats; other: MoveStats } | null
  /** Most frequent first: how often, and in how many games. */
  weaknesses: { weakness: Weakness; count: number; games: number }[]
  ratings: RatingTrend[]
}

/** `profile` has the statistics of the games analyzed so far. The last event is `done` or `error`. */
export type ProfileEvent =
  | { name: 'progress'; data: { done: number; total: number } }
  | { name: 'profile'; data: PlayerProfile }
  | { name: 'done'; data: object }
  | { name: 'error'; data: { detail: string } }

/** Analyze the player's latest games, or follow the analysis that is already going on. */
export const buildProfile = (username: string, signal: AbortSignal) =>
  postForEvents<ProfileEvent>(`${playerUrl(username)}/profile`, undefined, signal)

export const askForStudyPlan = (username: string, signal: AbortSignal) =>
  postForEvents<CoachEvent>(`${playerUrl(username)}/study-plan`, undefined, signal)

/** POST, then yield the server-sent events of the response. Rejects like `getJson`. */
async function* postForEvents<Event>(path: string, body: object | undefined, signal: AbortSignal): AsyncGenerator<Event> {
  let response: Response
  try {
    response = await fetch(path, {
      method: 'POST',
      signal,
      ...(body && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new Error(BACKEND_DOWN)
  }
  if (!response.ok || !response.body) throw await failure(response)

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? ''
    for (const block of blocks) yield parseEvent(block) as Event
  }
}

function parseEvent(block: string): unknown {
  const [event = '', data = ''] = block.split('\n')
  return { name: event.replace('event: ', ''), data: JSON.parse(data.replace('data: ', '')) }
}

async function failure(response: Response): Promise<Error> {
  const body = await response.json().catch(() => null)
  // The dev proxy answers with an empty 500 or 502 when the backend is down.
  return new Error(typeof body?.detail === 'string' ? body.detail : BACKEND_DOWN)
}
