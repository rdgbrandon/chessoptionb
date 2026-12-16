import { useState, type FormEvent } from 'react'
import { saveApiKey, type Vendor } from '../api'

interface VendorInfo {
  id: Vendor
  name: string
  product: string
  /** What an answer costs, in a few words. */
  price: string
  /** Where to create a key, and what that page is called. */
  keysUrl: string
  keysPage: string
  note: string
}

const VENDORS: [VendorInfo, ...VendorInfo[]] = [
  {
    id: 'gemini',
    name: 'Google',
    product: 'Gemini',
    price: 'Free plan',
    keysUrl: 'https://aistudio.google.com/apikey',
    keysPage: 'Google AI Studio',
    note: 'The free plan is enough for normal use. It has a daily limit, and you must be 18 or older. Outside Europe, Google may use what the app sends, such as your moves, to improve its products.',
  },
  {
    id: 'anthropic',
    name: 'Anthropic',
    product: 'Claude',
    price: 'Paid',
    keysUrl: 'https://platform.claude.com/settings/keys',
    keysPage: 'the Claude Console',
    note: 'Anthropic charges your account for every answer.',
  },
  {
    id: 'openai',
    name: 'OpenAI',
    product: 'ChatGPT',
    price: 'Paid',
    keysUrl: 'https://platform.openai.com/api-keys',
    keysPage: 'the OpenAI Platform',
    note: 'OpenAI charges your account for every answer. A ChatGPT subscription does not cover this.',
  },
]

/** Asks whose API key the user has, tells how to get one, and tries it out before it is saved. */
export default function KeyForm({ onSaved }: { onSaved: () => void }) {
  const [vendor, setVendor] = useState(VENDORS[0])
  const [key, setKey] = useState('')
  const [isChecking, setChecking] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setChecking(true)
    setError(null)
    try {
      await saveApiKey(vendor.id, key.trim())
      onSaved()
    } catch (problem) {
      setError((problem as Error).message)
      setChecking(false)
    }
  }

  return (
    <form onSubmit={submit} aria-label="Enter an API key">
      <fieldset disabled={isChecking}>
        <legend className="font-semibold">Whose key do you want to use?</legend>
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          {VENDORS.map((option) => (
            <label
              key={option.id}
              className="cursor-pointer rounded-md bg-raised px-4 py-3 ring-accent hover:bg-raised-hover has-checked:ring-2 has-focus-visible:outline-2 has-focus-visible:outline-white"
            >
              <input
                type="radio"
                name="vendor"
                className="sr-only"
                checked={vendor.id === option.id}
                onChange={() => {
                  setVendor(option)
                  setKey('')
                  setError(null)
                }}
              />
              <span className="font-semibold">{option.name}</span> ({option.product})
              <span className="mt-0.5 block text-sm text-ink-muted">
                {option.price}
                {option === VENDORS[0] && <strong className="text-white"> · Best choice</strong>}
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <ol className="mt-4 list-decimal space-y-1.5 pl-5 text-sm">
        <li>
          Open{' '}
          <a href={vendor.keysUrl} target="_blank" rel="noreferrer" className="font-semibold underline hover:text-white">
            {vendor.keysPage}
          </a>{' '}
          and sign in.
        </li>
        <li>Create an API key and copy it.</li>
        <li>Paste it here:</li>
      </ol>
      <div className="mt-2 flex flex-wrap gap-2">
        <input
          type="password"
          value={key}
          onChange={(event) => setKey(event.target.value)}
          disabled={isChecking}
          aria-label={`Your ${vendor.name} API key`}
          placeholder={`Your ${vendor.name} API key`}
          autoComplete="off"
          spellCheck={false}
          className="min-w-0 flex-1 basis-60 rounded-md border border-white/10 bg-page px-4 py-3 outline-none placeholder:text-ink-faint focus:border-accent"
        />
        <button
          type="submit"
          disabled={!key.trim() || isChecking}
          className="cursor-pointer rounded-md bg-accent px-5 py-3 font-bold text-white hover:bg-accent-hover disabled:cursor-default disabled:opacity-50"
        >
          {isChecking ? 'Trying it out…' : 'Save key'}
        </button>
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-[#f0a858]">
          {error}
        </p>
      )}
      <p className="mt-3 text-sm text-ink-muted">
        {vendor.note} The app keeps the key in a file on this computer and sends it only to {vendor.name}.
      </p>
    </form>
  )
}
