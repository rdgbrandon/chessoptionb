/** The human view: what players of the same level would play, on the board and in words. */
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { HumanMove } from '../api'
import { parseGame } from '../lib/pgn'
import { SAMPLE_PGN, SAMPLE_USERNAME } from '../test/sampleGame'
import { SAMPLE_REVIEW } from '../test/sampleReview'
import GameViewer from './GameViewer'

const game = parseGame(SAMPLE_PGN)

/** 11. Bg5, when Be2 was the engine's choice. */
const COMMON: HumanMove = {
  rating: 1240,
  rating_used: 1580,
  played_prob: 0.31,
  top_san: 'Be2',
  top_uci: 'f1e2',
  top_prob: 0.44,
  is_unusual: false,
  heat: { f4: 1, c5: 0.6, g2: 0.02 },
  top_squares: ['f4', 'c5'],
}

let predictions: Record<string, HumanMove>

beforeEach(() => {
  predictions = { '21': COMMON }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const prediction = predictions[url.match(/moves\/(\d+)\/human$/)?.[1] ?? '']
      if (!prediction) throw new TypeError('Failed to fetch')
      return new Response(JSON.stringify(prediction))
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

async function openMove(san: string, hasHumanModel = true) {
  render(
    <GameViewer
      gameId="game-1"
      pgn={SAMPLE_PGN}
      username={SAMPLE_USERNAME}
      analysis={{ status: 'done', review: SAMPLE_REVIEW }}
      onRetryAnalysis={() => {}}
      hasHumanModel={hasHumanModel}
    />,
    { wrapper: MemoryRouter },
  )
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: san }))
  return user
}

const board = () => screen.getByTestId('board')
const toggle = () => screen.getByRole('button', { name: 'Human view' })
const players = () => screen.findByRole('region', { name: 'Players at this level' })

it('shows the squares behind the move beside the engine’s choice, in the position before the move', async () => {
  const user = await openMove('Bg5')
  expect(board()).not.toHaveAttribute('data-heat')

  await user.click(toggle())
  await players()

  expect(toggle()).toHaveAttribute('aria-pressed', 'true')
  expect(board()).toHaveAttribute('data-fen', game.moves[19]!.fenAfter)
  expect(board()).toHaveAttribute('data-heat', 'f4 c5')
  expect(board()).toHaveAttribute('data-played-move', 'f4g5')
  expect(board()).toHaveAttribute('data-best-move', 'f1e2')
})

it('says how many players would play it, and that this is not what the player thought', async () => {
  const user = await openMove('Bg5')
  await user.click(toggle())

  const facts = await players()
  expect(facts).toHaveTextContent('players rated around 1250')
  const rows = within(facts).getAllByRole('listitem').map((row) => row.textContent)
  expect(rows).toEqual(['Played hereBg531', 'Most commonBe244', 'StockfishBe2'])
  expect(facts).toHaveTextContent('above all f4 and c5')
  expect(facts).toHaveTextContent('not what this player was thinking')
})

it('highlights nothing for an unusual move and says why', async () => {
  predictions['21'] = { ...COMMON, played_prob: 0.002, is_unusual: true, heat: {}, top_squares: [] }
  const user = await openMove('Bg5')
  await user.click(toggle())

  const facts = await players()
  expect(facts).toHaveTextContent('Bg5 is too unusual at this level to explain')
  expect(facts).toHaveTextContent('< 1')
  expect(board()).toHaveAttribute('data-heat', '')
})

it('stays on from move to move until it is switched off', async () => {
  predictions['22'] = { ...COMMON, top_san: 'Na4', top_uci: 'b6a4', heat: { b6: 1 }, top_squares: ['b6'] }
  const user = await openMove('Bg5')
  await user.click(toggle())
  await players()

  await user.keyboard('{ArrowRight}')
  expect(await players()).toHaveTextContent('Na4')
  expect(board()).toHaveAttribute('data-heat', 'b6')

  await user.click(toggle())
  expect(screen.queryByRole('region', { name: 'Players at this level' })).not.toBeInTheDocument()
  expect(board()).not.toHaveAttribute('data-heat')
  expect(board()).toHaveAttribute('data-fen', game.moves[21]!.fenAfter)
})

it('makes room for an engine line', async () => {
  const user = await openMove('Bg5')
  await user.click(toggle())
  await players()

  await user.click(screen.getByRole('button', { name: 'Best' }))
  expect(board()).not.toHaveAttribute('data-heat')
})

it('is not offered when the backend has no human model', async () => {
  await openMove('Bg5', false)
  expect(screen.queryByRole('button', { name: 'Human view' })).not.toBeInTheDocument()
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith('/human'))).toEqual([])
})
