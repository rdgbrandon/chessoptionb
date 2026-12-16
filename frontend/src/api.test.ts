import { afterEach, expect, it, vi } from 'vitest'
import { analyzeGame, askCoach, type AnalysisEvent } from './api'

/** A streamed response whose chunks are cut wherever the network happens to cut them. */
function stubStream(chunks: string[]) {
  const encoder = new TextEncoder()
  const body = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
  vi.stubGlobal('fetch', vi.fn(async () => new Response(body)))
}

async function collect(): Promise<AnalysisEvent[]> {
  const events: AnalysisEvent[] = []
  for await (const event of analyzeGame('game-1', new AbortController().signal)) events.push(event)
  return events
}

afterEach(() => vi.unstubAllGlobals())

it('reads events that are split or joined across chunks', async () => {
  stubStream([
    'event: progress\ndata: {"done": 0, "to',
    'tal": 2}\n\nevent: progress\ndata: {"done": 1, "total": 2}\n\nevent: err',
    'or\ndata: {"detail": "Stockfish stopped."}\n\n',
  ])

  expect(await collect()).toEqual([
    { name: 'progress', data: { done: 0, total: 2 } },
    { name: 'progress', data: { done: 1, total: 2 } },
    { name: 'error', data: { detail: 'Stockfish stopped.' } },
  ])
})

it('reports a backend that cannot be reached', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))))

  await expect(collect()).rejects.toThrow('backend is not responding')
})

it('sends a question to the coach and passes on why it was refused', async () => {
  const fetchStub = vi.fn(async () => new Response(JSON.stringify({ detail: 'This game has no such move.' }), { status: 404 }))
  vi.stubGlobal('fetch', fetchStub)

  const events = askCoach('game 1', { path: 'moves/99/explain', body: { side: 'black', coach: 'maren' } }, new AbortController().signal)

  await expect(events.next()).rejects.toThrow('This game has no such move.')
  expect(fetchStub).toHaveBeenCalledWith(
    '/api/games/game%201/moves/99/explain',
    expect.objectContaining({ method: 'POST', body: '{"side":"black","coach":"maren"}' }),
  )
})
