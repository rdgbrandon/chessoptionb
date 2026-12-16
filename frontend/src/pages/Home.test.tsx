/** The way into the app, for people with and without an account, and what they see while they wait. */
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import App from '../App'

const GAME = {
  id: 'game-1',
  side: 'white',
  opponent: 'Bob',
  opponent_rating: 1400,
  rating: 1500,
  outcome: 'win',
  reason: 'checkmated',
  time_class: 'daily',
  time_control: '1/86400',
  opening: 'Italian Game',
  end_time: 1_700_000_000,
}

/** Requests wait until the test answers them. */
let pending: Map<string, (body: unknown, status?: number) => void>

beforeEach(() => {
  pending = new Map()
  vi.stubGlobal(
    'fetch',
    vi.fn(
      (path: string) =>
        new Promise<Response>((resolve) =>
          pending.set(path, (body, status = 200) => resolve(new Response(JSON.stringify(body), { status }))),
        ),
    ),
  )
})
afterEach(() => vi.unstubAllGlobals())

function renderApp(path = '/') {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

it('shows the games of a demo player without any typing', async () => {
  const user = renderApp()
  await user.click(screen.getByRole('link', { name: 'Try it with erik' }))

  expect(screen.getByRole('status')).toHaveTextContent('Loading erik’s games from Chess.com…')
  pending.get('/api/players/erik/games')!([GAME])
  expect(await screen.findByText('Bob')).toBeVisible()

  expect(screen.getByRole('status')).toHaveTextContent('Loading the ratings…')
  pending.get('/api/players/erik')!({ username: 'erik', avatar: null, ratings: { daily: 1492 } })
  expect(await screen.findByText('1492')).toBeVisible()
  expect(screen.queryByRole('status')).toBeNull()
})

it('needs a name before it looks for games', async () => {
  const user = renderApp()
  expect(screen.getByRole('button', { name: 'Show games' })).toBeDisabled()
  await user.type(screen.getByLabelText('Chess.com username'), ' alice {Enter}')

  pending.get('/api/players/alice/games')!({ detail: 'Chess.com has no player named “alice”.' }, 404)
  expect(await screen.findByRole('alert')).toHaveTextContent('no player named “alice”')
})

it('says that the other coaches are on their way', async () => {
  renderApp('/coaches')
  expect(screen.getByText('Coach Maren')).toBeVisible()
  expect(screen.getByRole('status')).toHaveTextContent('Calling the other coaches…')

  pending.get('/api/coaches')!([])
  await vi.waitFor(() => expect(screen.queryByRole('status')).toBeNull())
})
