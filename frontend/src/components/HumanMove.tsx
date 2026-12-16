import type { HumanMove as Prediction, MoveReview } from '../api'
import { hasBetterMove } from '../lib/classification'
import { BEST_MOVE, PLAYED_MOVE } from '../lib/colors'
import type { GameMove } from '../lib/pgn'

interface HumanMoveProps {
  move: GameMove
  review: MoveReview
  /** Missing while it loads. */
  prediction: Prediction | null
  error: string | null
}

/** What players of the same level would play, next to the move from the game and the engine's choice. */
export default function HumanMove({ move, review, prediction, error }: HumanMoveProps) {
  if (error) return <p role="alert">{error}</p>
  if (!prediction) return <p role="status">Asking what players at this level would play…</p>

  const isMostCommon = prediction.top_uci === move.uci
  return (
    <section aria-label="Players at this level">
      <p>
        Out of 100 players rated around {roundTo(prediction.rating, 50)}, this many would play it, according to{' '}
        <a href="https://github.com/CSSLab/maia3" target="_blank" rel="noreferrer" className="underline hover:text-white">
          Maia-3
        </a>
        :
      </p>
      <ul className="mt-2 space-y-1.5 text-sm">
        <Row label="Played here" san={move.san} share={prediction.played_prob} color={PLAYED_MOVE} />
        {!isMostCommon && <Row label="Most common" san={prediction.top_san} share={prediction.top_prob} />}
        {hasBetterMove(review, move.uci) && <Row label="Stockfish" san={review.best.san} color={BEST_MOVE} />}
      </ul>
      <p className="mt-3 text-sm text-ink-muted">
        {prediction.is_unusual
          ? `${move.san} is too unusual at this level to explain, so no squares are highlighted.`
          : `The highlighted pieces speak most for ${move.san}, above all ${listed(prediction.top_squares)}. They explain the prediction, not what this player was thinking.`}
      </p>
    </section>
  )
}

interface RowProps {
  label: string
  san: string
  /** From 0 to 1. The engine has none. */
  share?: number
  /** Color of the arrow on the board, if there is one. */
  color?: string
}

function Row({ label, san, share, color }: RowProps) {
  return (
    <li className="grid grid-cols-[7.25rem_3.5rem_1fr_2rem] items-center gap-2">
      <span className="flex items-center gap-2 whitespace-nowrap text-ink-muted">
        <span className="size-2.5 shrink-0 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
        {label}
      </span>
      <span className="font-bold">{san}</span>
      {share !== undefined && (
        <>
          <span className="h-1.5 overflow-hidden rounded-full bg-black/25" aria-hidden="true">
            <span className="block h-full rounded-full bg-ink-muted" style={{ width: `${100 * share}%` }} />
          </span>
          <span className="text-right tabular-nums">{share < 0.005 ? '< 1' : Math.round(100 * share)}</span>
        </>
      )}
    </li>
  )
}

const roundTo = (value: number, step: number) => Math.round(value / step) * step
const listed = (squares: string[]) => new Intl.ListFormat('en').format(squares)
