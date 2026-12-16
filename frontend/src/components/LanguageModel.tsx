import { useState } from 'react'
import { FEATURES_URL, type Features } from '../api'
import { useJson } from '../hooks/useJson'
import KeyForm from './KeyForm'

/** Says which model writes the answers. On the user's own computer, it can be changed here. */
export default function LanguageModel() {
  const { data, retry } = useJson<Features>(FEATURES_URL)
  const [isOpen, setOpen] = useState(false)
  if (!data?.language_model) return null

  const { provider, model, is_ready: isReady } = data.language_model
  return (
    <section aria-label="The coach's language model" className="rounded-lg bg-panel p-4">
      <h2 className="font-bold">The coach's language model</h2>
      <p className="mt-1 text-sm text-ink-muted">
        {!isReady ? (
          'The coach cannot answer yet, because there is no API key.'
        ) : provider === 'ollama' ? (
          <>
            <strong>{model}</strong> runs on your own computer. It is free, and your questions stay there.
          </>
        ) : (
          <>
            The answers come from <strong>{model}</strong>, through the API key of whoever runs this app.
          </>
        )}
      </p>
      {data.accepts_key && (
        <button
          type="button"
          onClick={() => setOpen(!isOpen)}
          aria-expanded={isOpen}
          className="mt-3 cursor-pointer rounded-md bg-raised px-3 py-1.5 text-sm font-semibold hover:bg-raised-hover"
        >
          {isReady && provider !== 'ollama' ? 'Use another API key' : 'Enter an API key'}
        </button>
      )}
      {data.accepts_key && isOpen && (
        <div className="mt-4">
          <KeyForm
            onSaved={() => {
              setOpen(false)
              retry()
            }}
          />
        </div>
      )}
    </section>
  )
}
