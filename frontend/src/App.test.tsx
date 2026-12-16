import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'
import type { GameDetail, GameListItem } from './api'
import App from './App'
import { SAMPLE_PGN } from './test/sampleGame'

const GAME: GameListItem = {
  id: 'game-1',
  side: 'black',
  rating: 1240,
  opponent: 'Donald Byrne',
  opponent_rating: 1198,
  outcome: 'win',
  reason: 'checkmated',
  time_class: 'blitz',
  time_control: '180+2',
  end_time: 1_700_000_000,
  opening: 'Grunfeld Defense',
}
const DETAIL: GameDetail = { ...GAME, url: 'https://www.chess.com/game/live/1', pgn: SAMPLE_PGN }
const USER = 'Robert James Fischer'
const USER_API = '/api/players/Robert%20James%20Fischer'

type Reply = { status?: number; body?: unknown }

/** Serve canned replies by path; anything else behaves like a stopped backend. */
function stubApi(replies: Record<string, Reply>) {
  const fetchStub = vi.fn(async (path: string) => {
    const reply = replies[path]
    if (!reply) throw new TypeError('Failed to fetch')
    return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 })
  })
  vi.stubGlobal('fetch', fetchStub)
  return fetchStub
}

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

afterEach(() => vi.unstubAllGlobals())

it('goes from a username to the game list to a board facing the user', async () => {
  stubApi({
    [USER_API]: { body: { username: USER, avatar: null, ratings: { blitz: 1240 } } },
    [`${USER_API}/games`]: { body: [GAME] },
    '/api/games/game-1': { body: DETAIL },
  })
  const user = renderAt('/')

  await user.type(screen.getByRole('textbox', { name: 'Chess.com username' }), `  ${USER} {Enter}`)

  const row = await screen.findByRole('link', { name: /Donald Byrne/ })
  for (const text of ['(1198)', 'Won by checkmate', 'Blitz 3 | 2', 'Grunfeld Defense', 'Your rating: 1240']) {
    expect(row).toHaveTextContent(text)
  }

  expect(screen.getByRole('link', { name: 'Profile and study plan' })).toHaveAttribute(
    'href',
    '/players/Robert%20James%20Fischer/profile',
  )

  await user.click(row)
  expect(await screen.findByRole('heading', { name: 'Grunfeld Defense' })).toBeVisible()
  expect(screen.getByTestId('board')).toHaveAttribute('data-orientation', 'black')
})

it('does not search for an empty username', async () => {
  renderAt('/')
  expect(screen.getByRole('button', { name: 'Show games' })).toBeDisabled()
})

it('shows why a username was rejected', async () => {
  const detail = 'There is no Chess.com player named "nobody". Check the spelling.'
  stubApi({ '/api/players/nobody/games': { status: 404, body: { detail } } })
  renderAt('/players/nobody')

  expect(await screen.findByRole('alert')).toHaveTextContent(detail)
})

it('can try again after a failure', async () => {
  stubApi({})
  const user = renderAt('/players/alice')
  expect(await screen.findByRole('alert')).toHaveTextContent('backend is not responding')

  stubApi({ '/api/players/alice/games': { body: [GAME] } })
  await user.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByRole('link', { name: /Donald Byrne/ })).toBeVisible()
  expect(screen.queryByRole('alert')).toBeNull()
})

it('tells a player without games that there is nothing to review', async () => {
  stubApi({ '/api/players/alice/games': { body: [] } })
  renderAt('/players/alice')

  expect(await screen.findByText(/No standard chess games/)).toBeVisible()
})
