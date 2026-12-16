import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { createCoach, saveCoach, type Coach } from '../api'
import CoachAvatar from '../components/CoachAvatar'
import CoachForm from '../components/CoachForm'
import LanguageModel from '../components/LanguageModel'
import { Loading } from '../components/Status'
import { useCoaches } from '../hooks/useCoaches'
import { FOCUSES, TEACHING_STYLES } from '../lib/coaches'

const EXAMPLE = 'a retired sailor who explains chess with sea stories and never sugarcoats blunders'
const MIN_LENGTH = 3
const MAX_LENGTH = 400

/** Choose a coach, or create one from a description. */
export default function Coaches() {
  const { coaches, isReady, error, retry } = useCoaches()
  const presets = coaches.filter((coach) => coach.created_by === 'preset')
  const own = coaches.filter((coach) => coach.created_by === 'prompt')
  return (
    <main className="mx-auto max-w-5xl p-3 sm:p-6">
      <BackLink />
      <header className="mb-4">
        <h1 className="text-2xl font-bold">Choose your coach</h1>
        <p className="text-sm text-ink-muted">
          All coaches work from the same facts, checked by the engine. They differ in how they talk and in what they bring
          up first.
        </p>
      </header>
      {error && (
        <p role="alert" className="mb-3 rounded-lg bg-panel p-4">
          {error}{' '}
          <button type="button" onClick={retry} className="cursor-pointer font-semibold underline hover:text-white">
            Try again
          </button>
        </p>
      )}
      <Group title="Coaches" coaches={presets} />
      {!isReady && <Loading label="Calling the other coaches…" />}
      <div className="mt-6">
        <Creator />
      </div>
      {own.length > 0 && (
        <div className="mt-6">
          <Group title="Your own coaches" note="This browser remembers them." coaches={own} />
        </div>
      )}
      <div className="mt-6">
        <LanguageModel />
      </div>
    </main>
  )
}

/** To where the user came from, such as a review. */
function BackLink() {
  const navigate = useNavigate()
  const isFirstPage = useLocation().key === 'default'
  const style = 'text-sm font-semibold text-ink-muted hover:text-white'
  return (
    <nav className="mb-4">
      {isFirstPage ? (
        <Link to="/" className={style}>
          ← Home
        </Link>
      ) : (
        <button type="button" onClick={() => navigate(-1)} className={`cursor-pointer ${style}`}>
          ← Back
        </button>
      )}
    </nav>
  )
}

function Group({ title, note, coaches }: { title: string; note?: string; coaches: Coach[] }) {
  return (
    <section aria-label={title}>
      <h2 className="font-bold">{title}</h2>
      {note && <p className="text-sm text-ink-faint">{note}</p>}
      <ul className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {coaches.map((coach) => (
          <CoachCard key={coach.id} coach={coach} />
        ))}
      </ul>
    </section>
  )
}

function CoachCard({ coach }: { coach: Coach }) {
  const { current, choose, keep } = useCoaches()
  const [isEditing, setEditing] = useState(false)
  const creation = useCreation()
  const isCurrent = coach.id === current.id

  if (isEditing) {
    return (
      <li className="rounded-lg bg-panel p-4 sm:col-span-2 lg:col-span-3">
        <CoachForm
          coach={coach}
          onCancel={() => setEditing(false)}
          onSave={async (text) => {
            keep(await saveCoach(coach.id, text))
            setEditing(false)
          }}
        />
      </li>
    )
  }
  return (
    <li
      aria-label={coach.name}
      className={`flex flex-col rounded-lg bg-panel p-4 ${isCurrent ? 'ring-2 ring-accent' : ''}`}
    >
      <div className="flex gap-3">
        <CoachAvatar avatar={coach.avatar} className="size-16" />
        <div className="min-w-0">
          <h3 className="font-bold">{coach.name}</h3>
          <p className="text-sm text-ink-muted">{coach.tagline}</p>
        </div>
      </div>
      <p className="mt-3 flex flex-wrap gap-1.5 text-xs font-semibold text-ink-muted">
        <Tag>{TEACHING_STYLES[coach.teaching_style]}</Tag>
        {coach.focus.map((focus) => (
          <Tag key={focus}>{FOCUSES[focus]}</Tag>
        ))}
      </p>
      <p className="mt-3 flex-1 text-sm text-ink-muted">
        {coach.catchphrases[0] ? `“${coach.catchphrases[0]}”` : coach.voice.join(', ')}
      </p>
      <Notice creation={creation} />
      <div className="mt-3 flex flex-wrap gap-2">
        <Button onClick={() => choose(coach.id)} pressed={isCurrent} disabled={creation.isRunning}>
          {isCurrent ? 'Your coach' : 'Choose'}
        </Button>
        {coach.created_by === 'prompt' && (
          <>
            <Button onClick={() => setEditing(true)} disabled={creation.isRunning}>
              Edit
            </Button>
            <Button onClick={() => void creation.create(coach.source_prompt, coach.id)} disabled={creation.isRunning}>
              {creation.isRunning ? 'Inventing…' : 'Regenerate'}
            </Button>
          </>
        )}
      </div>
    </li>
  )
}

function Creator() {
  const [description, setDescription] = useState('')
  const creation = useCreation()
  const isLongEnough = description.trim().length >= MIN_LENGTH

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (await creation.create(description.trim())) setDescription('')
  }

  return (
    <form onSubmit={submit} aria-label="Create your own coach" className="rounded-lg bg-panel p-4">
      <h2 className="font-bold">Create your own coach</h2>
      <label htmlFor="description" className="text-sm text-ink-muted">
        Who should teach you? Describe the character and how they talk.
      </label>
      <textarea
        id="description"
        value={description}
        onChange={(event) => setDescription(event.target.value)}
        maxLength={MAX_LENGTH}
        rows={2}
        placeholder={`For example: ${EXAMPLE}`}
        className="mt-2 block w-full rounded-md border border-white/10 bg-page px-3 py-2 outline-none placeholder:text-ink-faint focus:border-accent"
      />
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button
          type="submit"
          disabled={!isLongEnough || creation.isRunning}
          className="cursor-pointer rounded-md bg-accent px-4 py-2 font-bold text-white hover:bg-accent-hover disabled:cursor-default disabled:opacity-50"
        >
          Create coach
        </button>
        {creation.isRunning && (
          <p role="status" className="flex items-center gap-2 text-sm text-ink-muted">
            <span
              className="size-4 animate-spin rounded-full border-2 border-ink-faint border-t-transparent"
              aria-hidden="true"
            />
            Inventing your coach…
          </p>
        )}
        {creation.created && (
          <p role="status" className="text-sm">
            {creation.created.name} is your coach now.
          </p>
        )}
      </div>
      <Notice creation={creation} />
    </form>
  )
}

type Creation = ReturnType<typeof useCreation>

/** Has a coach invented, and makes them the current one. */
function useCreation() {
  const { choose, keep } = useCoaches()
  const [isRunning, setRunning] = useState(false)
  const [created, setCreated] = useState<Coach | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  /** Returns whether it worked out. */
  async function create(description: string, replaces?: string): Promise<boolean> {
    setRunning(true)
    setCreated(null)
    setNotice(null)
    setError(null)
    try {
      const answer = await createCoach(description, replaces)
      setNotice(answer.notice)
      // Without a usable answer from the model, the backend offers a preset.
      const isNew = answer.coach.created_by === 'prompt'
      if (isNew) {
        keep(answer.coach)
        choose(answer.coach.id)
        setCreated(answer.coach)
      }
      return isNew
    } catch (problem) {
      setError((problem as Error).message)
      return false
    } finally {
      setRunning(false)
    }
  }

  return { isRunning, created, notice, error, create }
}

function Notice({ creation: { notice, error } }: { creation: Creation }) {
  if (error) {
    return (
      <p role="alert" className="mt-3 text-sm text-[#f0a858]">
        {error}
      </p>
    )
  }
  return notice && <p className="mt-3 text-sm text-ink-muted">{notice}</p>
}

const Tag = ({ children }: { children: ReactNode }) => <span className="rounded bg-raised px-2 py-0.5">{children}</span>

interface ButtonProps {
  onClick: () => void
  pressed?: boolean
  disabled?: boolean
  children: ReactNode
}

function Button({ onClick, pressed, disabled, children }: ButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={pressed}
      disabled={disabled}
      className="cursor-pointer rounded-md bg-raised px-3 py-1.5 text-sm font-semibold hover:bg-raised-hover disabled:cursor-default disabled:opacity-50 aria-pressed:bg-accent aria-pressed:text-white"
    >
      {children}
    </button>
  )
}
