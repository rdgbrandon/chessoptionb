import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'
import { parseGame } from '../lib/pgn'
import MoveList from './MoveList'

const { moves } = parseGame('1. e4 e5 2. Nf3 Nc6 3. Bb5 *')

it('puts each pair of moves on one numbered row', () => {
  render(<MoveList moves={moves} currentPly={0} onSelect={() => {}} />)

  const rows = screen.getAllByRole('listitem')
  expect(rows.map((row) => row.textContent)).toEqual(['1.e4e5', '2.Nf3Nc6', '3.Bb5'])
})

it('marks only the current move', () => {
  render(<MoveList moves={moves} currentPly={4} onSelect={() => {}} />)

  expect(screen.getAllByRole('button', { current: true }).map((button) => button.textContent)).toEqual(['Nc6'])
})

it('marks no move at the starting position', () => {
  render(<MoveList moves={moves} currentPly={0} onSelect={() => {}} />)

  expect(screen.queryByRole('button', { current: true })).toBeNull()
})

it('reports the ply of a clicked move', async () => {
  const onSelect = vi.fn()
  render(<MoveList moves={moves} currentPly={0} onSelect={onSelect} />)

  await userEvent.click(screen.getByRole('button', { name: 'Nf3' }))

  expect(onSelect).toHaveBeenCalledExactlyOnceWith(3)
})

it('leaves the white cell empty when black moves first', () => {
  const game = parseGame('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/4P3/4K3 b - - 0 30"]\n\n30... Kd7 31. e4 *')
  render(<MoveList moves={game.moves} currentPly={0} onSelect={() => {}} />)

  const firstRow = screen.getAllByRole('listitem')[0]!
  expect(within(firstRow).getAllByRole('button').map((button) => button.textContent)).toEqual(['Kd7'])
})
