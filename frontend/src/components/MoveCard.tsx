import type { MoveReview } from '../api'
import { CLASSIFICATIONS, describe } from '../lib/classification'
import { formatEvaluation } from '../lib/format'
import type { GameMove } from '../lib/pgn'
import ClassificationBadge from './ClassificationBadge'

/** The verdict on the current move, shown below it in the move list. */
export default function MoveCard({ move, review }: { move: GameMove; review: MoveReview }) {
  const { verdict, ink } = CLASSIFICATIONS[review.classification]
  const whiteLeads = review.evaluation.win_pct >= 50
  return (
    <section aria-label="Move review" className="mx-3 mt-1 mb-2 rounded-xl bg-raised p-4">
      <div className="flex items-center gap-2">
        <ClassificationBadge classification={review.classification} className="size-6" />
        <h2 className="flex-1 font-bold" style={{ color: ink }}>
          {move.san} {verdict}
        </h2>
        <span
          className={`rounded px-2 py-0.5 text-sm font-bold ${whiteLeads ? 'bg-white text-[#302e2b]' : 'bg-[#1b1a18] text-white'}`}
        >
          {formatEvaluation(review.evaluation)}
        </span>
      </div>
      <p className="mt-2 text-[15px] text-ink">{describe(review, move.uci)}</p>
    </section>
  )
}
