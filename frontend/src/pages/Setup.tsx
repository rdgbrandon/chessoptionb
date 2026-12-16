import KeyForm from '../components/KeyForm'
import { pieces } from '../components/pieces'

/** The first page of a new installation, as long as the coach has no API key. */
export default function Setup({ onSaved, onSkip }: { onSaved: () => void; onSkip: () => void }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-6 p-4">
      <header className="flex items-center gap-4">
        <span className="size-16 shrink-0" aria-hidden="true">
          {pieces.wN?.()}
        </span>
        <div>
          <h1 className="text-2xl font-bold">Give your coach a voice</h1>
          <p className="mt-1 text-ink-muted">
            The coach's words come from an AI model, and the app needs an API key to use one. You only do this once.
          </p>
        </div>
      </header>
      <div className="rounded-lg bg-panel p-4 sm:p-6">
        <KeyForm onSaved={onSaved} />
      </div>
      <button
        type="button"
        onClick={onSkip}
        className="cursor-pointer self-center text-sm font-semibold text-ink-muted underline hover:text-white"
      >
        Continue without the coach
      </button>
    </main>
  )
}
