/** The first start: the app asks for an API key. */
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { Features } from '../api'
import App from '../App'

const TITLE = 'Give your coach a voice'
let features: Features
let saved: unknown[]
let answer: { status: number; body: unknown }

beforeEach(() => {
  features = {
    human_model: false,
    language_model: { provider: 'gemini', model: 'gemini-3.5-flash-lite', is_ready: false },
    accepts_key: true,
  }
  saved = []
  answer = { status: 200, body: {} }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, options: RequestInit = {}) => {
      if (path === '/api/features') return new Response(JSON.stringify(features))
      if (path === '/api/api-key') {
        saved.push(JSON.parse(String(options.body)))
        return new Response(JSON.stringify(answer.body), { status: answer.status })
      }
      throw new TypeError('Failed to fetch')
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

function start() {
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  )
  return userEvent.setup()
}

it('asks for a key first and recommends the free one', async () => {
  const user = start()
  expect(await screen.findByRole('heading', { name: TITLE })).toBeVisible()
  expect(screen.getByRole('radio', { name: /Google \(Gemini\).*Free plan.*Best choice/ })).toBeChecked()
  expect(screen.getByRole('link', { name: 'Google AI Studio' })).toHaveAttribute(
    'href',
    'https://aistudio.google.com/apikey',
  )
  expect(screen.getByRole('button', { name: 'Save key' })).toBeDisabled()

  const field = screen.getByLabelText('Your Google API key')
  expect(field, 'nobody can read it over your shoulder').toHaveAttribute('type', 'password')
  await user.type(field, ' AQ.key ')
  features.language_model.is_ready = true
  await user.click(screen.getByRole('button', { name: 'Save key' }))

  expect(await screen.findByRole('textbox', { name: 'Chess.com username' })).toBeVisible()
  expect(saved).toEqual([{ vendor: 'gemini', key: 'AQ.key' }])
  expect(screen.queryByRole('heading', { name: TITLE })).toBeNull()
})

it('says why a key does not work, and lets the user correct it', async () => {
  answer = { status: 422, body: { detail: 'OpenAI did not accept the API key.' } }
  const user = start()
  await user.click(await screen.findByRole('radio', { name: /OpenAI/ }))
  await user.type(screen.getByLabelText('Your OpenAI API key'), 'sk-wrong{Enter}')

  expect(await screen.findByRole('alert')).toHaveTextContent('OpenAI did not accept the API key.')
  expect(screen.getByLabelText('Your OpenAI API key')).toBeEnabled()

  await user.click(screen.getByRole('radio', { name: /Google/ }))
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByLabelText('Your Google API key'), 'a key belongs to one vendor').toHaveValue('')
})

it('can be skipped', async () => {
  const user = start()
  await user.click(await screen.findByRole('button', { name: 'Continue without the coach' }))
  expect(screen.getByRole('textbox', { name: 'Chess.com username' })).toBeVisible()
})

it('never asks on a public site', async () => {
  features.accepts_key = false
  start()
  await new Promise((resolve) => setTimeout(resolve))
  expect(screen.getByRole('textbox', { name: 'Chess.com username' })).toBeVisible()
  expect(screen.queryByRole('heading', { name: TITLE })).toBeNull()
})
