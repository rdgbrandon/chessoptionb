import { useId, useState, type FormEvent, type ReactNode } from 'react'
import type { Avatar, Coach, CoachText, Focus } from '../api'
import { FOCUSES, HUMORS, MAX_FOCUSES, TEACHING_STYLES, VERBOSITIES } from '../lib/coaches'
import CoachAvatar from './CoachAvatar'

const FACES: Record<Avatar['face'], string> = { oval: 'Oval', round: 'Round', square: 'Square' }
const HAIR_STYLES: Record<Avatar['hair_style'], string> = {
  bald: 'Bald',
  short: 'Short',
  curly: 'Curly',
  long: 'Long',
  bun: 'Bun',
  ponytail: 'Ponytail',
  spiky: 'Spiky',
}
const ACCESSORIES: Record<Avatar['accessory'], string> = {
  none: 'None',
  scarf: 'Scarf',
  bow_tie: 'Bow tie',
  tie: 'Tie',
  cap: 'Cap',
  top_hat: 'Top hat',
  headband: 'Headband',
  earrings: 'Earrings',
  eyepatch: 'Eyepatch',
}

interface CoachFormProps {
  coach: Coach
  /** Rejects with an Error whose message is shown. */
  onSave: (text: CoachText) => Promise<void>
  onCancel: () => void
}

/** Change every part of a coach by hand. */
export default function CoachForm({ coach, onSave, onCancel }: CoachFormProps) {
  const [text, setText] = useState<CoachText>(coach)
  // Edited as lines, so that an empty one does not vanish while the user is still typing.
  const [voice, setVoice] = useState(coach.voice.join('\n'))
  const [sayings, setSayings] = useState(coach.catchphrases.join('\n'))
  const [isSaving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const change = (changes: Partial<CoachText>) => setText((before) => ({ ...before, ...changes }))
  const draw = (changes: Partial<Avatar>) =>
    setText((before) => ({ ...before, avatar: { ...before.avatar, ...changes } }))
  const { avatar, focus } = text

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      await onSave({ ...text, voice: linesOf(voice), catchphrases: linesOf(sayings) })
    } catch (problem) {
      setError((problem as Error).message)
      setSaving(false)
    }
  }

  function toggle(topic: Focus) {
    change({ focus: focus.includes(topic) ? focus.filter((other) => other !== topic) : [...focus, topic] })
  }

  return (
    <form onSubmit={submit} aria-label={`Edit ${coach.name}`} className="space-y-4">
      <div className="grid gap-4 md:grid-cols-2">
        <div className="space-y-3">
          <Text label="Name" value={text.name} onChange={(name) => change({ name })} maxLength={40} />
          <Text label="In one line" value={text.tagline} onChange={(tagline) => change({ tagline })} maxLength={90} />
          <Lines label="How the coach talks, one note per line" value={voice} onChange={setVoice} required />
          <Lines label="Sayings, one per line" value={sayings} onChange={setSayings} />
          <div className="grid grid-cols-3 gap-3">
            <Select
              label="Teaching"
              value={text.teaching_style}
              options={TEACHING_STYLES}
              onChange={(teaching_style) => change({ teaching_style })}
            />
            <Select
              label="Answers"
              value={text.verbosity}
              options={VERBOSITIES}
              onChange={(verbosity) => change({ verbosity })}
            />
            <Select label="Humor" value={text.humor} options={HUMORS} onChange={(humor) => change({ humor })} />
          </div>
          <fieldset>
            <legend className="text-sm text-ink-muted">Brings up first (up to {MAX_FOCUSES})</legend>
            <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
              {(Object.keys(FOCUSES) as Focus[]).map((topic) => (
                <Check
                  key={topic}
                  label={FOCUSES[topic]}
                  checked={focus.includes(topic)}
                  disabled={!focus.includes(topic) && focus.length >= MAX_FOCUSES}
                  onChange={() => toggle(topic)}
                />
              ))}
            </div>
          </fieldset>
        </div>

        <fieldset className="space-y-3">
          <legend className="text-sm text-ink-muted">Portrait</legend>
          <CoachAvatar avatar={avatar} name="Preview" className="size-32" />
          <div className="grid grid-cols-3 gap-3">
            <ColorInput label="Skin" value={avatar.skin} onChange={(skin) => draw({ skin })} />
            <ColorInput label="Hair color" value={avatar.hair_color} onChange={(hair_color) => draw({ hair_color })} />
            <ColorInput label="Outfit" value={avatar.outfit_color} onChange={(outfit_color) => draw({ outfit_color })} />
            <Select label="Face" value={avatar.face} options={FACES} onChange={(face) => draw({ face })} />
            <Select
              label="Hair"
              value={avatar.hair_style}
              options={HAIR_STYLES}
              onChange={(hair_style) => draw({ hair_style })}
            />
            <Select
              label="Accessory"
              value={avatar.accessory}
              options={ACCESSORIES}
              onChange={(accessory) => draw({ accessory })}
            />
          </div>
          <div className="flex gap-4">
            <Check label="Glasses" checked={avatar.glasses} onChange={() => draw({ glasses: !avatar.glasses })} />
            <Check label="Beard" checked={avatar.beard} onChange={() => draw({ beard: !avatar.beard })} />
          </div>
        </fieldset>
      </div>

      <p className="text-sm text-ink-faint">
        Text that names moves or tactics, or that would have the coach ignore the engine, is left out.
      </p>
      {error && (
        <p role="alert" className="text-sm text-[#f0a858]">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={isSaving}
          className="cursor-pointer rounded-md bg-accent px-4 py-2 font-bold text-white hover:bg-accent-hover disabled:cursor-default disabled:opacity-50"
        >
          {isSaving ? 'Saving…' : 'Save'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="cursor-pointer rounded-md bg-raised px-4 py-2 font-semibold hover:bg-raised-hover"
        >
          Cancel
        </button>
      </div>
    </form>
  )
}

const linesOf = (text: string) =>
  text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)

const FIELD = 'mt-1 block w-full rounded-md border border-white/10 bg-page px-2 py-1.5 outline-none focus:border-accent'

interface FieldProps<T> {
  label: string
  value: T
  onChange: (value: T) => void
}

function Field({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = useId()
  return (
    <div className="min-w-0 text-sm">
      <label htmlFor={id} className="text-ink-muted">
        {label}
      </label>
      {children(id)}
    </div>
  )
}

function Text({ label, value, onChange, maxLength }: FieldProps<string> & { maxLength: number }) {
  return (
    <Field label={label}>
      {(id) => (
        <input
          id={id}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          maxLength={maxLength}
          required
          className={FIELD}
        />
      )}
    </Field>
  )
}

function Lines({ label, value, onChange, required }: FieldProps<string> & { required?: boolean }) {
  return (
    <Field label={label}>
      {(id) => (
        <textarea
          id={id}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          rows={3}
          required={required}
          className={FIELD}
        />
      )}
    </Field>
  )
}

function Select<T extends string>({ label, value, options, onChange }: FieldProps<T> & { options: Record<T, string> }) {
  return (
    <Field label={label}>
      {(id) => (
        <select id={id} value={value} onChange={(event) => onChange(event.target.value as T)} className={FIELD}>
          {(Object.entries(options) as [T, string][]).map(([option, name]) => (
            <option key={option} value={option}>
              {name}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
}

function ColorInput({ label, value, onChange }: FieldProps<string>) {
  return (
    <Field label={label}>
      {(id) => (
        <input
          id={id}
          type="color"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          className={`${FIELD} h-9 cursor-pointer`}
        />
      )}
    </Field>
  )
}

interface CheckProps {
  label: string
  checked: boolean
  onChange: () => void
  disabled?: boolean
}

function Check({ label, checked, onChange, disabled }: CheckProps) {
  return (
    <label className="flex items-center gap-1.5 text-sm has-disabled:opacity-50">
      <input type="checkbox" checked={checked} onChange={onChange} disabled={disabled} className="accent-accent" />
      {label}
    </label>
  )
}
