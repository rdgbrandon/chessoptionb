import type { Side } from './lib/pgn'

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
  const body = await response.json().catch(() => null)
  if (response.ok && body !== null) return body as T
  // The dev proxy answers with an empty 500 or 502 when the backend is down.
  throw new Error(typeof body?.detail === 'string' ? body.detail : BACKEND_DOWN)
}

export const playerUrl = (username: string) => `/api/players/${encodeURIComponent(username)}`
export const playerGamesUrl = (username: string) => `${playerUrl(username)}/games`
export const gameUrl = (id: string) => `/api/games/${encodeURIComponent(id)}`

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
  best: { san: string; uci: string }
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
export async function* analyzeGame(id: string, signal: AbortSignal): AsyncGenerator<AnalysisEvent> {
  let response: Response
  try {
    response = await fetch(`${gameUrl(id)}/analyze`, { method: 'POST', signal })
  } catch (error) {
    if (signal.aborted) throw error
    throw new Error(BACKEND_DOWN)
  }
  if (!response.ok || !response.body) throw new Error(BACKEND_DOWN)

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() ?? ''
    for (const block of blocks) yield parseEvent(block)
  }
}

function parseEvent(block: string): AnalysisEvent {
  const [event = '', data = ''] = block.split('\n')
  return { name: event.replace('event: ', ''), data: JSON.parse(data.replace('data: ', '')) } as AnalysisEvent
}
