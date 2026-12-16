/** The coach inside the review: summary, explanations, engine lines, retries and chat. */
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { CoachEvent } from '../api'
import { parseGame } from '../lib/pgn'
import { SAMPLE_PGN, SAMPLE_USERNAME } from '../test/sampleGame'
import { SAMPLE_REVIEW } from '../test/sampleReview'
import GameViewer from './GameViewer'

const game = parseGame(SAMPLE_PGN)
const text = (words: string): CoachEvent => ({ name: 'text', data: { text: words } })
const DONE: CoachEvent = { name: 'done', data: {} }
const SUMMARY: CoachEvent[] = [
  {
    name: 'moments',
    data: [{ ply: 22, move_number: 11, side: 'black', san: 'Na4', classification: 'brilliant', best_san: 'Na4' }],
  },
  text('You won by checkmate.\n'),
  text('- Keep attacking.'),
  DONE,
]

/** Answers by path, such as "moves/21/explain". A function can hold back events until the test sends them. */
let answers: Record<string, CoachEvent[] | ReadableStream<Uint8Array>>
let requests: { path: string; body: unknown }[]

const encode = (event: CoachEvent) =>
  new TextEncoder().encode(`event: ${event.name}\ndata: ${JSON.stringify(event.data)}\n\n`)

function streamOf(events: CoachEvent[]) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      events.forEach((event) => controller.enqueue(encode(event)))
      controller.close()
    },
  })
}

/** A stream the test feeds event by event. */
function openStream() {
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const stream = new ReadableStream<Uint8Array>({ start: (own) => void (controller = own) })
  return { stream, send: (event: CoachEvent) => act(async () => controller.enqueue(encode(event))) }
}

beforeEach(() => {
  answers = { summary: SUMMARY }
  requests = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, options: RequestInit) => {
      const path = url.replace('/api/games/game-1/', '')
      requests.push({ path, body: JSON.parse(String(options.body)) })
      const answer = answers[path]
      if (!answer) throw new TypeError('Failed to fetch')
      return new Response(Array.isArray(answer) ? streamOf(answer) : answer)
    }),
  )
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function renderReview() {
  render(
    <GameViewer
      gameId="game-1"
      pgn={SAMPLE_PGN}
      username={SAMPLE_USERNAME}
      analysis={{ status: 'done', review: SAMPLE_REVIEW }}
      onRetryAnalysis={() => {}}
    />,
    { wrapper: MemoryRouter },
  )
  return userEvent.setup()
}

const board = () => screen.getByTestId('board')
const card = () => within(screen.getByRole('region', { name: 'Move review' }))
const button = (name: string) => card().getByRole('button', { name })

describe('summary', () => {
  it('comes without asking, and its key moments lead to the move', async () => {
    const user = renderReview()
    const summary = within(screen.getByRole('region', { name: 'Game summary' }))

    expect(await summary.findByText('You won by checkmate.')).toBeInTheDocument()
    expect(summary.getByText('Keep attacking.').tagName).toBe('LI')
    expect(requests).toEqual([{ path: 'summary', body: { side: 'black', coach: 'maren' } }])

    await user.click(summary.getByRole('button', { name: /11… Na4/ }))
    expect(board()).toHaveAttribute('data-fen', game.moves[21]!.fenAfter)
  })

  it('explains a problem and can try again', async () => {
    answers.summary = [{ name: 'error', data: { detail: 'Ollama is not running.' } }]
    const user = renderReview()
    expect(await screen.findByRole('alert')).toHaveTextContent('Ollama is not running.')

    answers.summary = SUMMARY
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText('You won by checkmate.')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('explanation', () => {
  it('grows sentence by sentence and starts over after a reset', async () => {
    const { stream, send } = openStream()
    answers['moves/21/explain'] = stream
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Explain'))
    expect(card().getByText('Thinking…')).toBeInTheDocument()

    await send(text('A first try.'))
    expect(card().getByText('A first try.')).toBeInTheDocument()
    await send({ name: 'reset', data: {} })
    expect(card().queryByText('A first try.')).toBeNull()

    await send(text('Your opponent attacks. '))
    await send(text('Be2 was better.'))
    await send(DONE)
    expect(card().getByText('Your opponent attacks. Be2 was better.')).toBeInTheDocument()
    expect(card().queryByRole('status')).toBeNull()
  })

  it('is still there when the user comes back to the move', async () => {
    answers['moves/21/explain'] = [text('Be2 was better.'), DONE]
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Explain'))
    await card().findByText('Be2 was better.')

    await user.keyboard('{ArrowRight}')
    expect(card().queryByText('Be2 was better.')).toBeNull()
    await user.keyboard('{ArrowLeft}')

    expect(card().getByText('Be2 was better.')).toBeInTheDocument()
    expect(requests.filter(({ path }) => path === 'moves/21/explain')).toHaveLength(1)
  })

  it('says so when the answer breaks off', async () => {
    answers['moves/21/explain'] = [text('Your opponent')]
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Explain'))

    expect(await card().findByRole('alert')).toHaveTextContent('stopped in the middle')
  })
})

describe('engine lines', () => {
  const line = () => within(card().getByRole('list', { name: 'Line' }))

  it('plays what follows a move on the board', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Show Moves'))
    expect(line().getAllByRole('button').map((move) => move.textContent)).toEqual(['Na4', 'Qa3'])
    expect(board()).toHaveAttribute('data-fen', game.moves[20]!.fenAfter)

    await act(() => vi.advanceTimersByTimeAsync(900))
    expect(line().getByRole('button', { current: true })).toHaveTextContent('Na4')
    expect(board()).toHaveAttribute('data-fen', game.moves[21]!.fenAfter)
  })

  it('shows the best line from the position before the move', async () => {
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Best'))
    expect(board()).toHaveAttribute('data-fen', game.moves[19]!.fenAfter)

    await user.click(line().getByRole('button', { name: 'Be2' }))
    expect(board().getAttribute('data-fen')).toContain('PP2BPPP')

    await user.click(button('Back to the game'))
    expect(board()).toHaveAttribute('data-fen', game.moves[20]!.fenAfter)
  })

  it('ends when the user steps on', async () => {
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Best'))
    await user.keyboard('{ArrowRight}{ArrowLeft}')

    expect(card().queryByRole('list', { name: 'Line' })).toBeNull()
    expect(board()).toHaveAttribute('data-fen', game.moves[20]!.fenAfter)
  })
})

describe('retry', () => {
  async function tryMove(from: string, to: string) {
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    await user.click(button('Retry'))
    expect(card().getByText(/Find a better move for white/)).toBeInTheDocument()
    for (const square of [from, to]) await user.click(board().querySelector(`[data-square="${square}"]`)!)
    return user
  }

  it('recognizes the best move', async () => {
    await tryMove('f1', 'e2')
    expect(card().getByText('Yes! Be2 is the best move.')).toBeInTheDocument()
  })

  it('accepts a move that is just as good', async () => {
    await tryMove('c5', 'a3')
    expect(card().getByText(/Qa3 is as good as the engine’s choice, Be2/)).toBeInTheDocument()
  })

  it('lets the user go on after a wrong move', async () => {
    const user = await tryMove('h2', 'h3')
    expect(card().getByText(/h3 is not it/)).toBeInTheDocument()

    await user.click(button('Retry'))
    expect(board()).toHaveAttribute('data-fen', game.moves[19]!.fenAfter)
  })

  it('ignores impossible moves', async () => {
    await tryMove('f1', 'f5')
    expect(card().getByText(/Find a better move/)).toBeInTheDocument()
  })

  it('is not offered for the best move', async () => {
    const user = renderReview()
    await user.click(screen.getByRole('button', { name: 'Na4' }))
    expect(button('Retry')).toBeDisabled()
    expect(button('Best')).toBeDisabled()
  })
})

it('goes on to the next strong move or error', async () => {
  const user = renderReview()
  await user.keyboard('{ArrowRight}')
  await user.click(button('Next'))
  expect(board()).toHaveAttribute('data-fen', game.moves[20]!.fenAfter)
  await user.click(button('Next'))
  await user.click(button('Next'))
  expect(board(), 'nothing notable is left, so it is simply the next move').toHaveAttribute(
    'data-fen',
    game.moves[22]!.fenAfter,
  )
})

describe('chat', () => {
  const log = () => within(screen.getByRole('log'))

  it('asks about the position on the board and remembers the conversation', async () => {
    answers.chat = [{ name: 'lookup', data: { tool: 'analyze_line' } }, text('It was the pin.'), DONE]
    const user = renderReview()
    await user.keyboard('{ArrowRight}')
    await user.click(screen.getByRole('tab', { name: 'Ask the coach' }))
    expect(screen.getByRole('textbox', { name: /after 1. Nf3/ })).toHaveFocus()

    await user.keyboard('Why?{Enter}')
    expect(await log().findByText('It was the pin.')).toBeInTheDocument()
    answers.chat = [text('Yes.'), DONE]
    await user.keyboard('Really?{Enter}')
    expect(await log().findByText('Yes.')).toBeInTheDocument()

    expect(requests.at(-1)).toEqual({
      path: 'chat',
      body: {
        side: 'black',
        coach: 'maren',
        ply: 1,
        turns: [
          { role: 'user', content: 'Why?' },
          { role: 'assistant', content: 'It was the pin.' },
          { role: 'user', content: 'Really?' },
        ],
      },
    })
  })

  it('keeps the conversation while the user looks at the review', async () => {
    answers.chat = [text('Nothing.'), DONE]
    const user = renderReview()
    await user.click(screen.getByRole('tab', { name: 'Ask the coach' }))
    await user.click(screen.getByRole('button', { name: 'What was my opponent threatening?' }))
    await log().findByText('Nothing.')

    await user.click(screen.getByRole('tab', { name: 'Review' }))
    await user.click(screen.getByRole('tab', { name: 'Ask the coach' }))

    expect(log().getByText('Nothing.')).toBeInTheDocument()
  })

  it('takes one question at a time', async () => {
    const { stream, send } = openStream()
    answers.chat = stream
    const user = renderReview()
    await user.click(screen.getByRole('tab', { name: 'Ask the coach' }))
    await user.keyboard('Why?{Enter}And then?')
    expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()

    await send(DONE)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Ask' })).toBeEnabled())
  })

  it('can repeat a question that failed', async () => {
    const user = renderReview()
    await user.click(screen.getByRole('tab', { name: 'Ask the coach' }))
    await user.keyboard('Why?{Enter}')
    expect(await log().findByRole('alert')).toHaveTextContent('backend is not responding')

    answers.chat = [text('Because.'), DONE]
    await user.click(log().getByRole('button', { name: 'Try again' }))

    expect(await log().findByText('Because.')).toBeInTheDocument()
    expect(log().getAllByText('Why?')).toHaveLength(1)
  })
})
