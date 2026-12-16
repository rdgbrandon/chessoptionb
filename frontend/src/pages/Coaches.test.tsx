/** Choosing, creating and changing coaches, and the choice for a single review. */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Coach, Features } from '../api'
import App from '../App'
import GameViewer from '../components/GameViewer'
import { CoachesProvider } from '../hooks/useCoaches'
import { DEFAULT_COACH, loadMemory } from '../lib/coaches'
import { SAMPLE_PGN, SAMPLE_USERNAME } from '../test/sampleGame'
import { SAMPLE_REVIEW } from '../test/sampleReview'

const OTIS: Coach = { ...DEFAULT_COACH, id: 'otis', name: 'Coach Otis', catchphrases: ['Everybody has been there.'] }
const SAILOR: Coach = {
  ...DEFAULT_COACH,
  id: 'abc',
  created_by: 'prompt',
  source_prompt: 'a sailor',
  name: 'Captain Brine',
  focus: ['tactics'],
}

const features = (provider: string, model: string): Features => ({
  human_model: false,
  language_model: { provider, model, is_ready: true },
  accepts_key: true,
})

/** Answers by method and path. A missing one behaves like a stopped backend. */
let answers: Record<string, { status?: number; body: unknown } | undefined>
let requests: { call: string; body: unknown }[]

beforeEach(() => {
  answers = {
    'GET /api/coaches': { body: [DEFAULT_COACH, OTIS] },
    'GET /api/coaches?own=abc': { body: [DEFAULT_COACH, OTIS, SAILOR] },
    'POST /api/coaches': { body: { coach: SAILOR, notice: null } },
    'PUT /api/coaches/abc': { body: { ...SAILOR, name: 'Skipper' } },
  }
  requests = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, options: RequestInit = {}) => {
      const call = `${options.method ?? 'GET'} ${path}`
      const body = options.body ? JSON.parse(String(options.body)) : undefined
      requests.push({ call, body })
      if (path.startsWith('/api/games/')) {
        const words = { name: 'text', data: { text: `The words of ${body.coach}.` } }
        return new Response(
          [words, { name: 'done', data: {} }]
            .map(({ name, data }) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`)
            .join(''),
        )
      }
      const answer = answers[call]
      if (!answer) throw new TypeError('Failed to fetch')
      return new Response(JSON.stringify(answer.body), { status: answer.status ?? 200 })
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

function renderCoaches() {
  render(
    <MemoryRouter initialEntries={['/coaches']}>
      <App />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

const card = (name: string) => within(screen.getByRole('listitem', { name }))
const create = async (user: ReturnType<typeof userEvent.setup>, description: string) => {
  await user.type(screen.getByLabelText(/Who should teach you/), description)
  await user.click(screen.getByRole('button', { name: 'Create coach' }))
}

describe('the coaches page', () => {
  it('remembers the chosen coach', async () => {
    const user = renderCoaches()
    await screen.findByRole('listitem', { name: 'Coach Otis' })
    expect(card('Coach Maren').getByRole('button', { name: 'Your coach' })).toHaveAttribute('aria-pressed', 'true')
    expect(card('Coach Otis').queryByRole('button', { name: 'Edit' }), 'presets stay as they are').toBeNull()

    await user.click(card('Coach Otis').getByRole('button', { name: 'Choose' }))

    expect(card('Coach Otis').getByRole('button', { name: 'Your coach' })).toBeInTheDocument()
    expect(card('Coach Maren').getByRole('button', { name: 'Choose' })).toBeInTheDocument()
    expect(loadMemory().current).toBe('otis')
  })

  it('creates a coach, who is the chosen one from then on', async () => {
    const user = renderCoaches()
    await screen.findByRole('listitem', { name: 'Coach Otis' })
    expect(screen.getByRole('button', { name: 'Create coach' })).toBeDisabled()

    await create(user, '  a sailor ')

    expect(await screen.findByText('Captain Brine is your coach now.')).toBeVisible()
    expect(requests.at(-1)).toEqual({ call: 'POST /api/coaches', body: { description: 'a sailor' } })
    const own = within(screen.getByRole('region', { name: 'Your own coaches' }))
    expect(own.getByRole('button', { name: 'Your coach' })).toBeInTheDocument()
    expect(loadMemory()).toMatchObject({ current: 'abc', own: ['abc'] })
  })

  it('tells what became of a description, and keeps no preset as an own coach', async () => {
    answers['POST /api/coaches'] = { body: { coach: DEFAULT_COACH, notice: 'Meet Coach Maren instead.' } }
    const user = renderCoaches()
    await create(user, 'something odd')

    expect(await screen.findByText('Meet Coach Maren instead.')).toBeVisible()
    expect(screen.queryByRole('region', { name: 'Your own coaches' })).toBeNull()
    expect(screen.getByLabelText(/Who should teach you/)).toHaveValue('something odd')
    expect(loadMemory().own).toEqual([])
  })

  it('explains why a coach could not be created', async () => {
    answers['POST /api/coaches'] = { status: 503, body: { detail: 'Ollama is not running.' } }
    const user = renderCoaches()
    await create(user, 'a sailor')

    expect(await screen.findByRole('alert')).toHaveTextContent('Ollama is not running.')
  })

  it('lets the user exchange the local model for an API key', async () => {
    answers['GET /api/features'] = { body: features('ollama', 'qwen') }
    const user = renderCoaches()
    const section = within(await screen.findByRole('region', { name: "The coach's language model" }))
    expect(section.getByText(/runs on your own computer/)).toBeVisible()

    await user.click(section.getByRole('button', { name: 'Enter an API key' }))
    await user.click(section.getByRole('radio', { name: /Anthropic/ }))
    await user.type(section.getByLabelText('Your Anthropic API key'), 'sk-ant-1')
    answers['PUT /api/api-key'] = { body: {} }
    answers['GET /api/features'] = { body: features('anthropic', 'claude') }
    await user.click(section.getByRole('button', { name: 'Save key' }))

    const after = within(await screen.findByRole('region', { name: "The coach's language model" }))
    expect(await after.findByText(/The answers come from/)).toHaveTextContent('claude')
    expect(requests).toContainEqual({ call: 'PUT /api/api-key', body: { vendor: 'anthropic', key: 'sk-ant-1' } })
    expect(after.queryByRole('form')).toBeNull()
    expect(after.getByRole('button', { name: 'Use another API key' })).toBeVisible()
  })

  it('only names the model on a public site', async () => {
    answers['GET /api/features'] = { body: { ...features('gemini', 'gemini-3.5-flash-lite'), accepts_key: false } }
    renderCoaches()
    const section = within(await screen.findByRole('region', { name: "The coach's language model" }))
    expect(section.getByText(/The answers come from/)).toHaveTextContent('gemini-3.5-flash-lite')
    expect(section.queryByRole('button')).toBeNull()
  })

  it('changes every field of an own coach by hand', async () => {
    localStorage.setItem('chess-coach.coaches', JSON.stringify({ own: ['abc'] }))
    const user = renderCoaches()
    await user.click((await screen.findAllByRole('button', { name: 'Edit' }))[0]!)
    const form = within(screen.getByRole('form', { name: 'Edit Captain Brine' }))

    await user.clear(form.getByLabelText('Name'))
    await user.type(form.getByLabelText('Name'), 'Skipper')
    await user.type(form.getByLabelText(/How the coach talks/), '{Enter}{Enter}tells sea stories')
    await user.selectOptions(form.getByLabelText('Accessory'), 'Eyepatch')
    await user.click(form.getByLabelText('Beard'))
    await user.click(form.getByLabelText('Openings'))
    await user.click(form.getByLabelText('Defense'))
    expect(form.getByLabelText('Endgames'), 'three topics are enough').toBeDisabled()
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('listitem', { name: 'Skipper' })).toBeInTheDocument()
    const { call, body } = requests.at(-1)!
    expect(call).toBe('PUT /api/coaches/abc')
    expect(body).toMatchObject({
      name: 'Skipper',
      voice: ['friendly', 'concrete', 'tells sea stories'],
      focus: ['tactics', 'openings', 'defense'],
      avatar: { accessory: 'eyepatch', beard: true },
    })
  })

  it('shows what is wrong with a change', async () => {
    localStorage.setItem('chess-coach.coaches', JSON.stringify({ own: ['abc'] }))
    const problem = { loc: ['body', 'name'], msg: 'Value error, a coach must be an original character' }
    answers['PUT /api/coaches/abc'] = { status: 422, body: { detail: [problem] } }
    const user = renderCoaches()
    await user.click((await screen.findAllByRole('button', { name: 'Edit' }))[0]!)
    await user.click(screen.getByRole('button', { name: 'Save' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('name: a coach must be an original character.')
    expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  })

  it('makes a coach again from the same description', async () => {
    localStorage.setItem('chess-coach.coaches', JSON.stringify({ own: ['abc'] }))
    answers['POST /api/coaches'] = { body: { coach: { ...SAILOR, name: 'Old Barnacle' }, notice: null } }
    const user = renderCoaches()
    await user.click(await screen.findByRole('button', { name: 'Regenerate' }))

    expect(await screen.findByRole('listitem', { name: 'Old Barnacle' })).toBeInTheDocument()
    expect(screen.queryByRole('listitem', { name: 'Captain Brine' })).toBeNull()
    expect(requests.at(-1)!.body).toEqual({ description: 'a sailor', replaces: 'abc' })
  })

  it('still has the default coach when the backend is down', async () => {
    delete answers['GET /api/coaches']
    const user = renderCoaches()
    expect(await screen.findByRole('alert')).toHaveTextContent('backend is not responding')
    expect(card('Coach Maren').getByRole('button', { name: 'Your coach' })).toBeInTheDocument()

    answers['GET /api/coaches'] = { body: [DEFAULT_COACH, OTIS] }
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('listitem', { name: 'Coach Otis' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('the coach of a review', () => {
  function renderReview() {
    const review = (
      <MemoryRouter>
        <CoachesProvider>
          <GameViewer
            gameId="game-1"
            pgn={SAMPLE_PGN}
            username={SAMPLE_USERNAME}
            analysis={{ status: 'done', review: SAMPLE_REVIEW }}
            onRetryAnalysis={() => {}}
          />
        </CoachesProvider>
      </MemoryRouter>
    )
    return { user: userEvent.setup(), ...render(review) }
  }
  const picker = () => screen.getByLabelText('Coach for this review')

  it('can be another one than for new reviews, and stays with the review', async () => {
    const { user, unmount } = renderReview()
    expect(await screen.findByText('The words of maren.')).toBeInTheDocument()
    expect(screen.getAllByRole('img', { name: 'Coach Maren' })).not.toHaveLength(0)

    await user.selectOptions(picker(), 'Coach Otis')
    expect(await screen.findByText('The words of otis.')).toBeInTheDocument()
    expect(screen.getAllByRole('img', { name: 'Coach Otis' })).not.toHaveLength(0)
    expect(loadMemory()).toMatchObject({ current: 'maren', byGame: { 'game-1': 'otis' } })

    unmount()
    renderReview()
    expect(await screen.findByText('The words of otis.')).toBeInTheDocument()
    expect(picker()).toHaveValue('otis')
  })

  it('keeps the explanations of each coach apart', async () => {
    const { user } = renderReview()
    await screen.findByText('The words of maren.')
    await user.click(screen.getByRole('button', { name: 'Bg5' }))
    const move = () => within(screen.getByRole('region', { name: 'Move review' }))
    await user.click(move().getByRole('button', { name: 'Explain' }))
    expect(await move().findByText('The words of maren.')).toBeInTheDocument()

    await user.selectOptions(picker(), 'Coach Otis')
    expect(move().queryByText('The words of maren.')).toBeNull()
    expect(move().getByRole('button', { name: 'Explain' })).toBeInTheDocument()

    await user.selectOptions(picker(), 'Coach Maren')
    expect(move().getByText('The words of maren.')).toBeInTheDocument()
  })

  it('waits until it is clear who the coach is', async () => {
    localStorage.setItem('chess-coach.coaches', JSON.stringify({ current: 'otis' }))
    renderReview()
    await waitFor(() => expect(picker()).toHaveValue('otis'))
    await screen.findByText('The words of otis.')

    const asked = requests.filter(({ call }) => call.endsWith('/summary')).map(({ body }) => body)
    expect(asked).toEqual([{ side: 'black', coach: 'otis' }])
  })
})
