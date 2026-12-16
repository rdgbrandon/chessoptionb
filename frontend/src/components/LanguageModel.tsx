import { useState, type ReactNode } from 'react'
import { FEATURES_URL, type Features } from '../api'
import { useJson } from '../hooks/useJson'

interface Vendor {
  /** As in API_VENDOR. */
  id: string
  name: string
  product: string
  keyName: string
  keysUrl: string
}

const VENDORS: Vendor[] = [
  {
    id: 'anthropic',
    name: 'Anthropic',
    product: 'Claude',
    keyName: 'ANTHROPIC_API_KEY',
    keysUrl: 'https://platform.claude.com/settings/keys',
  },
  {
    id: 'openai',
    name: 'OpenAI',
    product: 'ChatGPT',
    keyName: 'OPENAI_API_KEY',
    keysUrl: 'https://platform.openai.com/api-keys',
  },
  {
    id: 'gemini',
    name: 'Google',
    product: 'Gemini',
    keyName: 'GEMINI_API_KEY',
    keysUrl: 'https://aistudio.google.com/apikey',
  },
]

/** Says which model writes the answers. Whoever runs the local one can find out here how to use an API key instead. */
export default function LanguageModel() {
  const { data } = useJson<Features>(FEATURES_URL)
  const [isOpen, setOpen] = useState(false)
  const [vendor, setVendor] = useState<Vendor | null>(null)
  if (!data?.language_model) return null

  const { provider, model } = data.language_model
  const isLocal = provider === 'ollama'
  const current = VENDORS.find(({ id }) => id === provider)
  return (
    <section aria-label="The coach's language model" className="rounded-lg bg-panel p-4">
      <h2 className="font-bold">The coach's language model</h2>
      <p className="mt-1 text-sm text-ink-muted">
        {isLocal ? (
          <>
            <strong>{model}</strong> runs on your own computer. It is free, and your questions stay there.
          </>
        ) : (
          <>
            The answers come from <strong>{model}</strong>
            {current && ` by ${current.name}`}.
          </>
        )}
      </p>
      {isLocal && (
        <button
          type="button"
          onClick={() => setOpen(!isOpen)}
          aria-expanded={isOpen}
          className="mt-3 cursor-pointer rounded-md bg-raised px-3 py-1.5 text-sm font-semibold hover:bg-raised-hover"
        >
          Use my own API key
        </button>
      )}
      {isLocal && isOpen && (
        <>
          <fieldset className="mt-4">
            <legend className="font-semibold">Which key do you have?</legend>
            <div className="mt-2 flex flex-wrap gap-2">
              {VENDORS.map((option) => (
                <label
                  key={option.id}
                  className="cursor-pointer rounded-md bg-raised px-4 py-2 hover:bg-raised-hover has-checked:bg-accent has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-white"
                >
                  <input
                    type="radio"
                    name="vendor"
                    className="sr-only"
                    checked={vendor?.id === option.id}
                    onChange={() => setVendor(option)}
                  />
                  <span className="font-semibold">{option.name}</span> ({option.product})
                </label>
              ))}
            </div>
          </fieldset>
          {vendor && <Instructions key={vendor.id} vendor={vendor} />}
        </>
      )}
    </section>
  )
}

function Instructions({ vendor }: { vendor: Vendor }) {
  const lines = `LLM_PROVIDER=api\nAPI_VENDOR=${vendor.id}\n${vendor.keyName}=your-key`
  return (
    <div className="mt-4 text-sm">
      <h3 className="font-semibold">Where to put your {vendor.name} key</h3>
      <ol className="mt-2 list-decimal space-y-3 pl-5">
        <li>
          Open the file <Code>.env</Code> in the project's folder with a text editor. If there is none, copy{' '}
          <Code>.env.example</Code> and name the copy <Code>.env</Code>.
        </li>
        <li>
          Add these lines at the end, with your key in place of <Code>your-key</Code>:
          <Copyable text={lines} />
        </li>
        <li>
          Stop the app and start it again. With Docker, this command also leaves out the local model:
          <Copyable text="docker compose -f docker-compose.yml -f docker-compose.api-key.yml up --build" />
        </li>
      </ol>
      <p className="mt-3 text-ink-muted">
        No key yet?{' '}
        <a href={vendor.keysUrl} target="_blank" rel="noreferrer" className="underline hover:text-white">
          Create one at {vendor.name}
        </a>
        . {vendor.name} may charge for the answers, and your questions are sent there. Keep the key in this file only: do
        not share it or upload it to GitHub.
      </p>
    </div>
  )
}

const Code = ({ children }: { children: ReactNode }) => (
  <code className="rounded bg-page px-1 py-0.5 break-words">{children}</code>
)

function Copyable({ text }: { text: string }) {
  const [isCopied, setCopied] = useState(false)
  return (
    <div className="mt-1.5 flex items-start gap-2 rounded-md bg-page p-3">
      <pre className="min-w-0 flex-1 overflow-x-auto">{text}</pre>
      {/* Browsers only offer the clipboard on safe addresses, such as localhost. */}
      {navigator.clipboard && (
        <button
          type="button"
          onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true))}
          className="cursor-pointer rounded bg-raised px-2 py-1 text-xs font-semibold hover:bg-raised-hover"
        >
          {isCopied ? 'Copied' : 'Copy'}
        </button>
      )}
    </div>
  )
}
