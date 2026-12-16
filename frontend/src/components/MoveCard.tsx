import type { ReactNode } from 'react'
import type { MoveReview } from '../api'
import type { BoardView, BoardViewControls } from '../hooks/useBoardView'
import type { CoachAnswer as Answer } from '../hooks/useCoach'
import { CLASSIFICATIONS, describe, hasBetterMove } from '../lib/classification'
import { formatEvaluation } from '../lib/format'
import { moveLabel, type GameMove } from '../lib/pgn'
import ClassificationBadge from './ClassificationBadge'
import CoachAnswer from './CoachAnswer'
import CoachBubble from './CoachBubble'

interface MoveCardProps {
  move: GameMove
  review: MoveReview
  fenBefore: string
  board: BoardViewControls
  explanation?: Answer
  /** What players of the same level would play, while the board shows that. */
  humans?: ReactNode
  /** Switch the comparison with other players on or off. Missing if there is none. */
  onToggleHumans?: () => void
  onExplain: () => void
  /** Open the chat about this move. */
  onAsk: () => void
  /** Go to the next move worth a look. Missing at the end of the game. */
  onNext?: () => void
}

/** The coach's word on the current move, shown below it in the move list. */
export default function MoveCard({
  move,
  review,
  fenBefore,
  board,
  explanation,
  humans,
  onToggleHumans,
  onExplain,
  onAsk,
  onNext,
}: MoveCardProps) {
  const { verdict, ink } = CLASSIFICATIONS[review.classification]
  const whiteLeads = review.evaluation.win_pct >= 50
  const canImprove = hasBetterMove(review, move.uci)
  const { view } = board

  return (
    <CoachBubble
      label="Move review"
      actions={
        <>
          <Action icon={RETRY} onClick={() => board.startRetry(fenBefore)} disabled={!canImprove}>
            Retry
          </Action>
          <Action
            icon={BEST}
            onClick={() => board.playFrom(fenBefore, review.best.line, `The engine’s line instead of ${move.san}`)}
            disabled={!canImprove}
          >
            Best
          </Action>
          <Action icon={NEXT} onClick={() => onNext?.()} disabled={!onNext} primary>
            Next
          </Action>
        </>
      }
    >
      <div className="mb-2 flex items-center gap-2">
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

      {view?.kind === 'line' && <LineSteps view={view} onSelect={board.showStep} />}
      {view?.kind === 'retry' && <p>{retryMessage(view, move, review)}</p>}
      {!view && (explanation ? <CoachAnswer answer={explanation} onRetry={onExplain} /> : <p>{describe(review, move.uci)}</p>)}
      {humans && <div className="mt-3 border-t border-white/10 pt-3">{humans}</div>}

      <div className="mt-3 flex flex-wrap gap-2">
        {view ? (
          <InnerButton onClick={board.close}>Back to the game</InnerButton>
        ) : (
          <>
            {!explanation && <InnerButton onClick={onExplain}>Explain</InnerButton>}
            {review.continuation.length > 0 && (
              <InnerButton onClick={() => board.playFrom(move.fenAfter, review.continuation, `Best play after ${moveLabel(move)}`)}>
                Show Moves
              </InnerButton>
            )}
            {onToggleHumans && (
              <InnerButton onClick={onToggleHumans} pressed={Boolean(humans)}>
                Human view
              </InnerButton>
            )}
            {explanation && <InnerButton onClick={onAsk}>Ask a question</InnerButton>}
          </>
        )}
      </div>
    </CoachBubble>
  )
}

function LineSteps({ view, onSelect }: { view: BoardView & { kind: 'line' }; onSelect: (shown: number) => void }) {
  return (
    <>
      <p className="text-sm text-ink-muted">{view.title}</p>
      <ol aria-label="Line" className="mt-2 flex flex-wrap gap-1">
        {view.moves.map(({ san }, index) => (
          <li key={index}>
            <button
              type="button"
              aria-current={index + 1 === view.shown || undefined}
              onClick={() => onSelect(index + 1)}
              className="cursor-pointer rounded bg-black/15 px-2 py-0.5 font-semibold text-ink-muted hover:text-white aria-[current]:bg-[#6b6a66] aria-[current]:text-white"
            >
              {san}
            </button>
          </li>
        ))}
      </ol>
    </>
  )
}

function retryMessage({ attempt }: BoardView & { kind: 'retry' }, move: GameMove, review: MoveReview): string {
  if (!attempt) return `Find a better move for ${move.side}. Drag a piece, or click it and then its square.`
  if (attempt.uci === review.best.uci) return `Yes! ${attempt.san} is the best move.`
  if (review.good_moves.includes(attempt.uci)) return `${attempt.san} is as good as the engine’s choice, ${review.best.san}.`
  if (attempt.uci === move.uci) return `${attempt.san} is the move from the game. Press Retry to look for another one.`
  return `${attempt.san} is not it. Press Retry for another try, or Best to see the answer.`
}

const RETRY = 'M5 5v5h5M5.5 10a7.5 7.5 0 1 1-1 5'
const BEST = 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5L20 20'
const NEXT = 'M9 5l7 7-7 7'

interface ActionProps {
  icon: string
  onClick: () => void
  disabled: boolean
  primary?: boolean
  children: string
}

function Action({ icon, onClick, disabled, primary, children }: ActionProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`flex h-10 flex-1 cursor-pointer items-center justify-center gap-2 rounded-md font-semibold disabled:cursor-default disabled:opacity-40 ${
        primary ? 'bg-accent text-white hover:bg-accent-hover' : 'bg-raised text-ink-muted hover:bg-raised-hover'
      }`}
    >
      <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d={icon} />
      </svg>
      {children}
    </button>
  )
}

/** `pressed` makes it a switch. */
function InnerButton({ onClick, pressed, children }: { onClick: () => void; pressed?: boolean; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={pressed}
      className="cursor-pointer rounded-md bg-[#4b4a47] px-3 py-1.5 text-sm font-semibold text-ink-muted hover:bg-[#565552] hover:text-white aria-pressed:bg-accent aria-pressed:text-white"
    >
      {children}
    </button>
  )
}
