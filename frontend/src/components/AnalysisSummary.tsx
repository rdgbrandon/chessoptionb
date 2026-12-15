import type { AnalysisState } from '../hooks/useAnalysis'
import type { ParsedGame, Side } from '../lib/pgn'
import EvalGraph from './EvalGraph'
import { Failure } from './Status'

interface AnalysisSummaryProps {
  analysis: AnalysisState
  onRetry: () => void
  game: ParsedGame
  currentPly: number
  onSelect: (ply: number) => void
}

/** Top of the review panel: progress while the engine works, then the graph and both accuracies. */
export default function AnalysisSummary({ analysis, onRetry, game, currentPly, onSelect }: AnalysisSummaryProps) {
  if (analysis.status === 'failed') return <Failure message={analysis.message} onRetry={onRetry} />

  if (analysis.status === 'running') {
    const { done, total } = analysis
    return (
      <div className="flex min-h-[9rem] shrink-0 flex-col justify-center gap-2 px-4">
        <p role="status" className="text-sm text-ink-muted">
          {total ? `Analyzing move ${done}/${total}` : 'Starting the analysis…'}
        </p>
        <div className="h-1.5 overflow-hidden rounded-full bg-raised">
          <div
            className="h-full rounded-full bg-accent transition-[width]"
            style={{ width: total ? `${(done / total) * 100}%` : 0 }}
          />
        </div>
      </div>
    )
  }

  const { review } = analysis
  return (
    <div className="shrink-0 px-3 pt-3 pb-2">
      <EvalGraph moves={game.moves} review={review} currentPly={currentPly} onSelect={onSelect} />
      <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
        {(['white', 'black'] as const).map((side) => (
          <Accuracy key={side} side={side} name={game[side].name} value={review.accuracy[side]} />
        ))}
      </dl>
      <p className="mt-1 text-xs text-ink-faint">Approximate accuracy. Chess.com’s own number will differ.</p>
    </div>
  )
}

function Accuracy({ side, name, value }: { side: Side; name: string; value: number | null }) {
  return (
    <div className="flex items-center justify-between gap-2 rounded bg-raised/60 px-2 py-1">
      <dt className="truncate text-ink-muted">{name}</dt>
      <dd
        className={`rounded px-1.5 font-bold ${side === 'white' ? 'bg-white text-[#302e2b]' : 'bg-[#1b1a18] text-white'}`}
      >
        {value === null ? '–' : value.toFixed(1)}
      </dd>
    </div>
  )
}
