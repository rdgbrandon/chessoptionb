import type { Evaluation } from '../api'
import { formatEvaluation } from '../lib/format'
import type { Side } from '../lib/pgn'

interface EvalBarProps {
  evaluation?: Evaluation
  orientation: Side
}

/** Vertical bar: the share of white is white's chance to win. Level until an evaluation is known. */
export default function EvalBar({ evaluation, orientation }: EvalBarProps) {
  const winPct = evaluation?.win_pct ?? 50
  const whiteLeads = winPct >= 50
  // The number sits at the end of the side that is ahead.
  const labelAtBottom = whiteLeads === (orientation === 'white')
  const text = evaluation ? formatEvaluation(evaluation, 1).replace(/^[+-]/, '') : ''

  return (
    <div
      role="img"
      aria-label={evaluation ? `Evaluation ${formatEvaluation(evaluation)}` : 'Evaluation not available yet'}
      className="relative w-5 shrink-0 overflow-hidden rounded-sm bg-[#403e3b] sm:w-6"
    >
      <div
        className={`absolute inset-x-0 bg-[#f4f4f2] transition-[height] duration-300 ${orientation === 'white' ? 'bottom-0' : 'top-0'}`}
        style={{ height: `${winPct}%` }}
      />
      <span
        className={`absolute inset-x-0 text-center text-[10px] font-bold ${labelAtBottom ? 'bottom-1' : 'top-1'} ${
          whiteLeads ? 'text-[#403e3b]' : 'text-[#f4f4f2]'
        }`}
      >
        {text}
      </span>
    </div>
  )
}
