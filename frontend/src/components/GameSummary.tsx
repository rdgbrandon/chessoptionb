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
      {summary.moments && (
        <div className="mb-3">
          <KeyMoments moments={summary.moments} onSelect={onSelect} />
        </div>
      )}
      <CoachAnswer answer={summary} onRetry={onRetry} />
    </CoachBubble>
  )
}
