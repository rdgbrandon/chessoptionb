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
