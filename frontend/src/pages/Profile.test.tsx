/** The profile page: statistics that fill up, the study plan once they are complete, and what can go wrong. */
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { CoachEvent, MoveStats, PlayerProfile, ProfileEvent, Results } from '../api'
import App from '../App'

const results = (wins: number, draws: number, losses: number): Results => ({
  games: wins + draws + losses,
  wins,
  draws,
  losses,
  score_pct: Math.round((100 * (wins + draws / 2)) / (wins + draws + losses)),
  accuracy: 82.5,
})
const moves = (error_pct: number, blunders: number): MoveStats => ({
  moves: 200,
  errors: 2 * error_pct,
  blunders,
  error_pct,
  blunder_pct: blunders / 2,
  accuracy: 80,
})
const PROFILE: PlayerProfile = {
  username: 'alice',
  first_game: 1_700_000_000,
  last_game: 1_700_900_000,
  results: results(5, 1, 4),
  moves: moves(20, 14),
  errors_explained: 12,
  blunders_per_game: 1.4,
  by_color: [
    { name: 'white', ...results(4, 0, 1) },
    { name: 'black', ...results(1, 1, 3) },
  ],
  by_time_class: [{ name: 'blitz', ...results(5, 1, 4) }],
  by_opening: [
    { name: 'Sicilian Defense', side: 'black', ...results(1, 0, 3) },
    { name: 'Ponziani Opening', side: 'white', ...results(1, 0, 0) },
  ],
  by_phase: [
    { phase: 'opening', ...moves(10, 1) },
    { phase: 'endgame', ...moves(30, 13) },
  ],
  clock: { low: moves(35, 5), other: moves(15, 9) },
  weaknesses: [{ weakness: 'hanging_piece', count: 9, games: 1 }],
  ratings: [
    {
      time_class: 'blitz',
      points: [
        { end_time: 1_700_000_000, rating: 1250 },
        { end_time: 1_700_500_000, rating: 1260 },
        { end_time: 1_700_900_000, rating: 1242 },
      ],
      change: -8,
    },
  ],
}

type AnyEvent = ProfileEvent | CoachEvent
const progress = (done: number, total: number): ProfileEvent => ({ name: 'progress', data: { done, total } })
const statistics = (changes: Partial<PlayerProfile> = {}): ProfileEvent => ({
  name: 'profile',
  data: { ...PROFILE, ...changes },
})
const DONE: CoachEvent = { name: 'done', data: {} }
const PLAN: CoachEvent[] = [
  { name: 'text', data: { text: 'You won 5 of 10 games.\n' } },
  { name: 'text', data: { text: '- Look for hanging pieces.\n- Study rook endgames.\n' } },
  { name: 'text', data: { text: 'Enjoy your games!' } },
  DONE,
]

/** One answer for each request to the profile; the plan always gets the same one. */
let profileAnswers: (AnyEvent[] | ReadableStream<Uint8Array>)[]
let planAnswer: CoachEvent[]
let requests: string[]

const encode = (event: AnyEvent) =>
  new TextEncoder().encode(`event: ${event.name}\ndata: ${JSON.stringify(event.data)}\n\n`)

function streamOf(events: AnyEvent[]) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      events.forEach((event) => controller.enqueue(encode(event)))
      controller.close()
    },
  })
}

beforeEach(() => {
  planAnswer = PLAN
  requests = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const path = url.replace('/api/players/alice/', '')
      requests.push(path)
      const answer = path === 'study-plan' ? planAnswer : path === 'profile' ? profileAnswers.shift() : undefined
      if (!answer) throw new TypeError('Failed to fetch')
      return new Response(Array.isArray(answer) ? streamOf(answer) : answer)
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

function renderProfile(...answers: typeof profileAnswers) {
  profileAnswers = answers
  render(
    <MemoryRouter initialEntries={['/players/alice/profile']}>
      <App />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

const section = (name: string) => within(screen.getByRole('heading', { name }).closest('section')!)

it('shows the statistics and then the plan', async () => {
  renderProfile([progress(0, 10), progress(10, 10), statistics(), DONE])

  expect(await screen.findByText('Enjoy your games!')).toBeVisible()
  expect(screen.getByText('5 won · 1 drawn · 4 lost')).toBeVisible()
  expect(screen.getByText('−8 over 3 games')).toBeVisible()
  expect(section('What goes wrong').getByRole('listitem')).toHaveTextContent('Left a piece hangingin 1 game9×')
  expect(section('Errors by phase').getAllByRole('listitem')[1]).toHaveTextContent('13 blunders')
  expect(section('Errors by time left').getAllByRole('listitem')[0]).toHaveTextContent('35%')
  expect(screen.getByRole('row', { name: /^Sicilian Defense \(black\)/ })).toHaveTextContent('1–0–3')
  expect(screen.queryByText(/Ponziani/), 'a single game says little').toBeNull()
})

it('numbers the steps of the plan and keeps the last words at the end', async () => {
  renderProfile([progress(10, 10), statistics(), DONE])

  const last = await screen.findByText('Enjoy your games!')
  const steps = screen.getByText('Study rook endgames.').closest('ol')!
  expect(within(steps).getAllByRole('listitem').map((step) => step.textContent)).toEqual([
    'Look for hanging pieces.',
    'Study rook endgames.',
  ])
  expect(steps.compareDocumentPosition(last) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

it('fills up while the games are analyzed, and asks for the plan only at the end', async () => {
  let controller!: ReadableStreamDefaultController<Uint8Array>
  const stream = new ReadableStream<Uint8Array>({ start: (own) => void (controller = own) })
  const send = (event: AnyEvent) => act(async () => controller.enqueue(encode(event)))
  renderProfile(stream)
  expect(screen.getByText('Loading the latest games…')).toBeInTheDocument()

  await send(progress(3, 10))
  await send(statistics({ results: results(2, 0, 1) }))

  expect(await screen.findByText(/Learned from 3 of 10 games/)).toBeVisible()
  expect(screen.getByText('2 won · 0 drawn · 1 lost')).toBeVisible()
  expect(screen.getByText(/I will write your plan/)).toBeVisible()
  expect(requests).toEqual(['profile'])

  await send(statistics())
  await send(DONE)

  expect(await screen.findByText('Study rook endgames.')).toBeVisible()
  expect(screen.getByText('5 won · 1 drawn · 4 lost')).toBeVisible()
  expect(screen.queryByText(/Learned from/)).toBeNull()
})

it('asks again when the host ends the answer early, as long as there is progress', async () => {
  renderProfile([progress(0, 10), progress(6, 10), statistics()], [progress(6, 10), progress(10, 10), statistics(), DONE])

  expect(await screen.findByText('Enjoy your games!')).toBeVisible()
  expect(requests).toEqual(['profile', 'profile', 'study-plan'])
})

it('gives up when asking again does not help', async () => {
  renderProfile([progress(6, 10), statistics()], [progress(6, 10), statistics()])

  expect(await screen.findByRole('alert')).toHaveTextContent('stopped before it was finished')
  expect(requests).toEqual(['profile', 'profile'])
})

it('explains an error, keeps what is there and can try again', async () => {
  const user = renderProfile(
    [progress(2, 10), statistics(), { name: 'error', data: { detail: 'Stockfish was not found.' } }],
    [progress(10, 10), statistics(), DONE],
  )
  expect(await screen.findByRole('alert')).toHaveTextContent('Stockfish was not found.')
  expect(screen.getByText('5 won · 1 drawn · 4 lost')).toBeVisible()

  await user.click(screen.getByRole('button', { name: 'Try again' }))

  expect(await screen.findByText('Enjoy your games!')).toBeVisible()
  expect(screen.queryByRole('alert')).toBeNull()
})

it('says so if there are no games', async () => {
  renderProfile([progress(0, 0), DONE])

  expect(await screen.findByText(/No standard chess games to learn from/)).toBeVisible()
  expect(requests).toEqual(['profile'])
})

it('shows the rating of the game under the mouse', async () => {
  renderProfile([progress(10, 10), statistics(), DONE])
  const chart = await screen.findByRole('img', { name: /^Blitz rating over 3 games: from 1250 to 1242/ })
  chart.getBoundingClientRect = () => ({ left: 0, width: 480 }) as DOMRect

  fireEvent.mouseMove(chart, { clientX: 240 })
  expect(screen.getByRole('tooltip')).toHaveTextContent('1260')

  fireEvent.mouseLeave(chart)
  expect(screen.queryByRole('tooltip')).toBeNull()
})

it('draws a rating that never changed without complaints', async () => {
  const complaints = vi.spyOn(console, 'error').mockImplementation(() => {})
  const points = [1, 2, 3].map((end_time) => ({ end_time, rating: 1447 }))
  renderProfile([progress(10, 10), statistics({ ratings: [{ time_class: 'bullet', points, change: 0 }] }), DONE])

  expect(await screen.findByText('±0 over 3 games')).toBeVisible()
  expect(complaints).not.toHaveBeenCalled()
  complaints.mockRestore()
})
