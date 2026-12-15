import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { parseGame } from '../lib/pgn'
import { SAMPLE_PGN, SAMPLE_USERNAME } from '../test/sampleGame'
import GameViewer from './GameViewer'

const game = parseGame(SAMPLE_PGN)
const board = () => screen.getByTestId('board')
const fenAt = (ply: number) => (ply === 0 ? game.startFen : game.moves[ply - 1]!.fenAfter)

function renderReview(username = SAMPLE_USERNAME) {
  render(<GameViewer pgn={SAMPLE_PGN} username={username} />)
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
  render(<GameViewer pgn="1. e4 e5 2. Ke3 *" username="anyone" />)

  expect(screen.getByRole('alert')).toHaveTextContent('could not be read')
})
