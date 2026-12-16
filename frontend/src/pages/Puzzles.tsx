import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { puzzlesUrl, tryMove, type Puzzle, type Verdict, type Weakness } from '../api'
import Board from '../components/Board'
import CoachBubble from '../components/CoachBubble'
import { Failure, Loading } from '../components/Status'
import { positionOf, useBoardView } from '../hooks/useBoardView'
import { Speaker, useCoaches } from '../hooks/useCoaches'
import { useJson } from '../hooks/useJson'
import { formatDate } from '../lib/format'
import { WEAKNESSES } from '../lib/weaknesses'

/** The player's own mistakes of one kind, to be solved again. */
export default function Puzzles() {
  const { username = '', weakness = '' } = useParams()
  const { data: puzzles, error, retry } = useJson<Puzzle[]>(puzzlesUrl(username, weakness))
  const { current } = useCoaches()
  const [index, setIndex] = useState(0)
  const puzzle = puzzles?.[index]

  return (
    <main className="mx-auto max-w-5xl p-3 sm:p-6">
      <nav className="mb-4">
        <Link
          to={`/players/${encodeURIComponent(username)}/profile`}
          className="text-sm font-semibold text-ink-muted hover:text-white"
        >
          ← {username}’s profile
        </Link>
      </nav>
      <header className="mb-4">
        <h1 className="text-2xl font-bold">Your own puzzles</h1>
        <p className="text-sm text-ink-muted">
          {WEAKNESSES[weakness as Weakness] ?? 'Unknown topic'}: positions from your games, the costliest first.
        </p>
      </header>
      {error && <Failure message={error} onRetry={retry} />}
      {!error && !puzzles && <Loading label="Setting up your positions…" />}
      {puzzles && !puzzle && (
        <p className="rounded-lg bg-panel p-10 text-center text-ink-muted">
          No clear mistake of this kind in your games yet.
        </p>
      )}
      {puzzles && puzzle && (
        <Speaker value={current}>
          <Solver
            key={index}
            puzzle={puzzle}
            username={username}
            place={`${index + 1} of ${puzzles.length}`}
            onNext={index + 1 < puzzles.length ? () => setIndex(index + 1) : undefined}
          />
        </Speaker>
      )}
    </main>
  )
}

interface SolverProps {
  puzzle: Puzzle
  username: string
  /** Such as "2 of 14". */
  place: string
  onNext?: () => void
}

function Solver({ puzzle, username, place, onNext }: SolverProps) {
  const board = useBoardView(0)
  const { view } = board
  const attempt = view?.kind === 'retry' ? view.attempt : undefined
  const { verdict, error } = useVerdict(puzzle, attempt?.uci)
  const isSolved = verdict?.verdict === 'best' || verdict?.verdict === 'good'
  // Without a view, the position waits for the first try.
  const position = view ? positionOf(view) : { fen: puzzle.fen }
  const startAgain = () => board.startRetry(puzzle.fen)

  return (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
      <div className="w-full lg:w-[32rem] lg:shrink-0">
        <Board
          {...position}
          orientation={puzzle.side}
          onMove={view?.kind !== 'line' && !attempt ? (from, to) => board.tryMove(from, to, puzzle.fen) : undefined}
        />
      </div>
      <div className="min-w-0 flex-1 rounded-lg bg-panel pt-2">
        <CoachBubble
          label="Puzzle"
          actions={
            <>
              {attempt && !isSolved && <Button onClick={startAgain}>Try again</Button>}
              {view?.kind === 'line' ? (
                <Button onClick={startAgain}>Back to the position</Button>
              ) : (
                <Button
                  onClick={() => board.playFrom(puzzle.fen, puzzle.line, `The engine plays ${puzzle.best_san}.`)}
                >
                  Show answer
                </Button>
              )}
              {onNext && (
                <Button onClick={onNext} isPrimary>
                  Next
                </Button>
              )}
            </>
          }
        >
          <h2 className="font-bold">Puzzle {place}</h2>
          <p className="mt-1">
            You are {puzzle.side} against {puzzle.opponent} and played {puzzle.played_san} here. Find something better.
          </p>
          <div className="my-2 min-h-12" aria-live="polite">
            {view?.kind === 'line' && <p>{view.title}</p>}
            {attempt &&
              (error ? (
                <p className="text-[#f0a858]">{error}</p>
              ) : (
                <p>{verdict ? message(verdict, puzzle) : 'Checking with the engine…'}</p>
              ))}
          </div>
          <Link
            to={`/players/${encodeURIComponent(username)}/games/${puzzle.game_id}`}
            className="text-sm text-ink-muted underline hover:text-white"
          >
            The whole game, {formatDate(puzzle.end_time)}
          </Link>
        </CoachBubble>
      </div>
    </div>
  )
}

/** The engine's judgment of the move that was tried. */
function useVerdict({ game_id, ply }: Puzzle, move: string | undefined) {
  const [state, setState] = useState<{ verdict?: Verdict; error?: string }>({})
  useEffect(() => {
    setState({})
    if (!move) return
    const controller = new AbortController()
    tryMove(game_id, ply, move, controller.signal).then(
      (verdict) => setState({ verdict }),
      (error: Error) => {
        if (!controller.signal.aborted) setState({ error: error.message })
      },
    )
    return () => controller.abort()
  }, [game_id, ply, move])
  return state
}

function message({ san, verdict }: Verdict, { best_san, played_san }: Puzzle): string {
  if (verdict === 'best') return `Yes! ${san} is the best move.`
  if (verdict === 'good') return `Yes! ${san} is as good as the engine’s choice, ${best_san}.`
  if (san === played_san) return `${san} is the move from the game. Look for another one.`
  return `${san} is not it. Try again, or look at the answer.`
}

function Button({ onClick, isPrimary, children }: { onClick: () => void; isPrimary?: boolean; children: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`h-10 flex-1 cursor-pointer rounded-md px-2 font-semibold ${
        isPrimary ? 'bg-accent text-white hover:bg-accent-hover' : 'bg-raised text-ink-muted hover:bg-raised-hover'
      }`}
    >
      {children}
    </button>
  )
}
