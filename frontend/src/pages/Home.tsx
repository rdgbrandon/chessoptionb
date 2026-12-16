import { Link } from 'react-router'
import { pieces } from '../components/pieces'
import UsernameForm from '../components/UsernameForm'

/** The example account in Chess.com's own API documentation. Its owner plays most days. */
const DEMO_USERNAME = 'erik'

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-xl flex-col items-center justify-center gap-6 p-4">
      <div className="flex items-end" aria-hidden="true">
        <span className="size-20">{pieces.wN?.()}</span>
        <span className="-ml-4 size-20">{pieces.bB?.()}</span>
      </div>
      <div className="text-center">
        <h1 className="text-3xl font-bold">Chess Coach</h1>
        <p className="mt-2 text-ink-muted">Enter a Chess.com username to see the latest games and review one.</p>
      </div>
      <div className="w-full rounded-lg bg-panel p-4">
        <UsernameForm />
        <p className="mt-3 text-sm text-ink-muted">
          No account at hand?{' '}
          <Link to={`/players/${DEMO_USERNAME}`} className="font-semibold underline hover:text-white">
            Try it with {DEMO_USERNAME}
          </Link>
        </p>
      </div>
      <Link to="/coaches" className="text-sm font-semibold text-ink-muted underline hover:text-white">
        Choose or create your coach
      </Link>
    </main>
  )
}
