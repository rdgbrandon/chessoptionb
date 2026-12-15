import { Chess } from 'chess.js'
import { describe, expect, it } from 'vitest'
import { parseGame, sideOf } from './pgn'
import { SAMPLE_PGN, SAMPLE_USERNAME } from './sampleGame'

const CHESSCOM_PGN = `[Event "Live Chess"]
[Date "2024.01.02"]
[White "Alice"]
[Black "Bob"]
[Result "1-0"]
[WhiteElo "1240"]
[BlackElo "1198"]

1. e4 {[%clk 0:04:59.9]} 1... e5 {[%clk 0:04:58]} 2. Qh5 {[%clk 0:04:55.1]} 2... Nc6 {[%clk 0:04:50]} 3. Bc4 {[%clk 0:04:54]} 3... Nf6 {[%clk 0:04:41]} 4. Qxf7# {[%clk 0:04:52]} 1-0`

describe('parseGame', () => {
  it('reads the whole sample game, which ends in checkmate', () => {
    const game = parseGame(SAMPLE_PGN)

    expect(game.moves).toHaveLength(82)
    expect(game.moves.at(-1)).toMatchObject({ ply: 82, moveNumber: 41, side: 'black', san: 'Rc2#' })
    expect(new Chess(game.moves.at(-1)!.fenAfter).isCheckmate()).toBe(true)
  })

  it('reads a Chess.com PGN with clock comments and ratings', () => {
    const game = parseGame(CHESSCOM_PGN)

    expect(game.moves.map((move) => move.san)).toEqual(['e4', 'e5', 'Qh5', 'Nc6', 'Bc4', 'Nf6', 'Qxf7#'])
    expect(game.white).toEqual({ name: 'Alice', rating: '1240' })
    expect(game.result).toBe('1-0')
  })

  it('keeps the start position and numbering of a game that starts with black to move', () => {
    const fen = '4k3/8/8/8/8/8/4P3/4K3 b - - 0 30'
    const game = parseGame(`[SetUp "1"]\n[FEN "${fen}"]\n\n30... Kd7 31. e4 *`)

    expect(game.startFen).toBe(fen)
    expect(game.moves.map(({ moveNumber, side }) => [moveNumber, side])).toEqual([
      [30, 'black'],
      [31, 'white'],
    ])
  })

  it('rejects an illegal move', () => {
    expect(() => parseGame('1. e4 e5 2. Ke3 *')).toThrow()
  })
})

describe('sideOf', () => {
  const game = parseGame(SAMPLE_PGN)

  it('finds the side of the user, ignoring case', () => {
    expect(sideOf(game, SAMPLE_USERNAME.toUpperCase())).toBe('black')
    expect(sideOf(game, 'donald byrne')).toBe('white')
  })

  it('defaults to white for an unknown user', () => {
    expect(sideOf(game, 'someone else')).toBe('white')
  })
})
