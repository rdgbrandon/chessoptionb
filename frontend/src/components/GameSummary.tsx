import type { CoachAnswer as Answer } from '../hooks/useCoach'
import CoachAnswer from './CoachAnswer'
import CoachBubble from './CoachBubble'
import KeyMoments from './KeyMoments'

interface GameSummaryProps {
  summary: Answer
  onRetry: () => void
  onSelect: (ply: number) => void
}

/** The coach's view of the whole game, shown above the first move. */
export default function GameSummary({ summary, onRetry, onSelect }: GameSummaryProps) {
  return (
    <CoachBubble label="Game summary">
      <h2 className="mb-2 font-bold">Your game at a glance</h2>
      <CoachAnswer answer={summary} onRetry={onRetry} />
      {summary.moments && (
        <>
          <h3 className="mt-4 mb-2 text-sm font-bold text-ink-muted">Key moments</h3>
          <KeyMoments moments={summary.moments} onSelect={onSelect} />
        </>
      )}
    </CoachBubble>
  )
}
