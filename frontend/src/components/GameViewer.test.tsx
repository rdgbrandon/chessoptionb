import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import type { AnalysisState } from '../hooks/useAnalysis'
import { parseGame } from '../lib/pgn'
import { SAMPLE_REVIEW } from '../test/sampleReview'
import { SAMPLE_PGN, SAMPLE_USERNAME } from '../test/sampleGame'
import GameViewer from './GameViewer'

const game = parseGame(SAMPLE_PGN)
const board = () => screen.getByTestId('board')
const fenAt = (ply: number) => (ply === 0 ? game.startFen : game.moves[ply - 1]!.fenAfter)

const RUNNING: AnalysisState = { status: 'running', done: 23, total: 82 }

function renderReview(username = SAMPLE_USERNAME, analysis = RUNNING, onRetry = () => {}) {
  render(
    <GameViewer gameId="game-1" pgn={SAMPLE_PGN} username={username} analysis={analysis} onRetryAnalysis={onRetry} />,
    { wrapper: MemoryRouter },
  )
  return userEvent.setup()
}

describe('navigation', () => {
  it('steps with the left and right arrow keys', async () => {
    const user = renderReview()
    expect(board()).toHaveAttribute('data-fen', fenAt(0))

    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}')
    expect(board()).toHaveAttribute('data-fen', fenAt(3))

    await user.keyboard('{ArrowLeft}')
    expect(board()).toHaveAttribute('data-fen', fenAt(2))
  })

  it('jumps to the end and the start, and stops there', async () => {
    const user = renderReview()

    await user.keyboard('{ArrowDown}{ArrowRight}')
    expect(board()).toHaveAttribute('data-fen', fenAt(82))
    expect(screen.getByRole('button', { name: 'Next move' })).toBeDisabled()

    await user.keyboard('{ArrowUp}{ArrowLeft}')
    expect(board()).toHaveAttribute('data-fen', fenAt(0))
    expect(screen.getByRole('button', { name: 'Previous move' })).toBeDisabled()
  })

  it('goes to a clicked move and continues from there', async () => {
    const user = renderReview()

    await user.click(screen.getByRole('button', { name: 'Be6' }))
    expect(board()).toHaveAttribute('data-fen', fenAt(34))

    await user.keyboard('{ArrowRight}')
    expect(board()).toHaveAttribute('data-fen', fenAt(35))
  })

  it('ignores arrow keys while the user types in a field', async () => {
    const user = renderReview()
    const input = document.body.appendChild(document.createElement('input'))

    await user.type(input, 'abc{ArrowLeft}{ArrowRight}')
    input.remove()

    expect(board()).toHaveAttribute('data-fen', fenAt(0))
  })
})

describe('orientation', () => {
  it('puts the side the user played at the bottom', () => {
    renderReview('Robert James Fischer')
    expect(board()).toHaveAttribute('data-orientation', 'black')
  })

  it('keeps white at the bottom for a user who played white', () => {
    renderReview('Donald Byrne')
    expect(board()).toHaveAttribute('data-orientation', 'white')
  })

  it('flips on request without losing the current move', async () => {
    const user = renderReview()
    await user.keyboard('{ArrowRight}')

    await user.click(screen.getByRole('button', { name: 'Flip board' }))

    expect(board()).toHaveAttribute('data-orientation', 'white')
    expect(board()).toHaveAttribute('data-fen', fenAt(1))
  })
})

it('explains when a PGN cannot be read', () => {
  render(<GameViewer gameId="game-1" pgn="1. e4 e5 2. Ke3 *" username="anyone" analysis={RUNNING} onRetryAnalysis={() => {}} />)

  expect(screen.getByRole('alert')).toHaveTextContent('could not be read')
})

describe('analysis', () => {
  const DONE: AnalysisState = { status: 'done', review: SAMPLE_REVIEW }
  const card = () => screen.getByRole('region', { name: 'Move review' })

  it('shows progress while the engine works, and the game can already be stepped through', async () => {
    const user = renderReview()
    expect(screen.getByText('Analyzing move 23/82')).toBeInTheDocument()

    await user.keyboard('{ArrowRight}')
    expect(board()).toHaveAttribute('data-fen', fenAt(1))
  })

  it('explains an error and points at the better move', async () => {
    const user = renderReview(SAMPLE_USERNAME, DONE)
    await user.click(screen.getByRole('button', { name: 'Bg5' }))

    expect(card()).toHaveTextContent('Bg5 is a blunder')
    expect(card()).toHaveTextContent('The best move was Be2.')
    expect(card()).toHaveTextContent('-2.40')
    expect(board()).toHaveAttribute('data-best-move', 'f1e2')
    expect(screen.getByRole('img', { name: 'Evaluation -2.40' })).toBeInTheDocument()
  })

  it('recommends nothing after a book move or the best move', async () => {
    const user = renderReview(SAMPLE_USERNAME, DONE)
    await user.keyboard('{ArrowRight}')
    expect(card()).toHaveTextContent('A known opening move.')
    expect(board()).not.toHaveAttribute('data-best-move')

    await user.click(screen.getByRole('button', { name: 'Na4' }))
    expect(card()).toHaveTextContent('Na4 is brilliant')
    expect(board()).not.toHaveAttribute('data-best-move')
  })

  it('marks only notable moves in the list', () => {
    renderReview(SAMPLE_USERNAME, DONE)
    const list = screen.getByRole('list', { name: 'Moves' })
    expect(within(list).getAllByRole('img').map((badge) => badge.getAttribute('aria-label'))).toEqual([
      'Blunder',
      'Brilliant',
    ])
  })

  it('shows both accuracies and says that they are approximate', () => {
    renderReview(SAMPLE_USERNAME, DONE)
    expect(screen.getByText('92.3')).toBeInTheDocument()
    expect(screen.getByText('98.0')).toBeInTheDocument()
    expect(screen.getByText(/Approximate accuracy/)).toBeInTheDocument()
  })

  it('offers to try again when the analysis fails', async () => {
    const onRetry = vi.fn()
    const user = renderReview(SAMPLE_USERNAME, { status: 'failed', message: 'Stockfish could not be started.' }, onRetry)

    expect(screen.getByRole('alert')).toHaveTextContent('Stockfish could not be started.')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })
})
