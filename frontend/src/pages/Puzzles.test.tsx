/** The user's own mistakes as puzzles: trying moves, looking at the answer, going on. */
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Puzzle, Verdict } from '../api'
import App from '../App'

/** Scholar's mate is on the board, and white played d3 instead. */
const PUZZLE: Puzzle = {
  game_id: 'game-1',
  ply: 7,
  weakness: 'missed_mate',
  side: 'white',
  fen: 'r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4',
  played_san: 'd3',
  best_san: 'Qxf7#',
  line: ['h5f7'],
  opponent: 'Bob',
  end_time: 1_700_000_000,
}
const SECOND: Puzzle = { ...PUZZLE, game_id: 'game-2', opponent: 'Carol' }

let puzzles: Puzzle[]
let verdict: Verdict | null
let tried: { path: string; body: unknown }[]

beforeEach(() => {
  puzzles = [PUZZLE, SECOND]
  verdict = { san: 'Qxf7#', verdict: 'best' }
  tried = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, options: RequestInit = {}) => {
      if (path === '/api/players/alice/puzzles/missed_mate') return new Response(JSON.stringify(puzzles))
      if (path === '/api/coaches') return new Response('[]')
      if (path.endsWith('/try')) {
        tried.push({ path, body: JSON.parse(String(options.body)) })
        return verdict
          ? new Response(JSON.stringify(verdict))
          : new Response(JSON.stringify({ detail: 'Stockfish was not found.' }), { status: 503 })
      }
      throw new TypeError('Failed to fetch')
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

async function renderPuzzles() {
  render(
    <MemoryRouter initialEntries={['/players/alice/puzzles/missed_mate']}>
      <App />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

const board = () => screen.getByTestId('board')
const button = (name: string) => screen.getByRole('button', { name })

/** Move a piece by clicking its square and then the target. */
async function play(user: ReturnType<typeof userEvent.setup>, from: string, to: string) {
  for (const square of [from, to]) await user.click(document.querySelector(`[data-square="${square}"]`)!)
}

it('has the engine check every try', async () => {
  const user = await renderPuzzles()
  expect(await screen.findByText(/You are white against Bob and played d3 here/)).toBeVisible()
  expect(board()).toHaveAttribute('data-fen', PUZZLE.fen)

  await play(user, 'h5', 'f7')

  expect(await screen.findByText('Yes! Qxf7# is the best move.')).toBeVisible()
  expect(tried).toEqual([{ path: '/api/games/game-1/moves/7/try', body: { move: 'h5f7' } }])
  expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull()
})

it('gives another try after a wrong move', async () => {
  verdict = { san: 'Nf3', verdict: 'wrong' }
  const user = await renderPuzzles()
  await screen.findByText('Puzzle 1 of 2')
  await play(user, 'g1', 'f3')
  expect(await screen.findByText(/Nf3 is not it/)).toBeVisible()
  expect(board()).not.toHaveAttribute('data-fen', PUZZLE.fen)

  await user.click(button('Try again'))
  expect(board()).toHaveAttribute('data-fen', PUZZLE.fen)
  expect(screen.queryByText(/is not it/)).toBeNull()

  verdict = { san: 'd3', verdict: 'wrong' }
  await play(user, 'd2', 'd3')
  expect(await screen.findByText(/d3 is the move from the game/)).toBeVisible()
})

it('shows the answer on the board and goes back', async () => {
  const user = await renderPuzzles()
  await screen.findByText('Puzzle 1 of 2')
  await user.click(button('Show answer'))

  expect(screen.getByText('The engine plays Qxf7#.')).toBeVisible()
  await waitFor(() => expect(board().dataset.fen).toContain('pppp1Qpp'), { timeout: 2000 })

  await user.click(button('Back to the position'))
  expect(board()).toHaveAttribute('data-fen', PUZZLE.fen)
})

it('goes on until the last puzzle', async () => {
  const user = await renderPuzzles()
  await screen.findByText('Puzzle 1 of 2')
  await user.click(button('Next'))

  expect(screen.getByText('Puzzle 2 of 2')).toBeVisible()
  expect(screen.getByText(/against Carol/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Next' })).toBeNull()
})

it('says why a move could not be checked', async () => {
  verdict = null
  const user = await renderPuzzles()
  await screen.findByText('Puzzle 1 of 2')
  await play(user, 'h5', 'f7')

  expect(await screen.findByText('Stockfish was not found.')).toBeVisible()
  expect(button('Try again')).toBeEnabled()
})

it('says so if there is nothing to practice', async () => {
  puzzles = []
  await renderPuzzles()

  expect(await screen.findByText(/No clear mistake of this kind/)).toBeVisible()
})
