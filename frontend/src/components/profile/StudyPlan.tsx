import { useStudyPlan } from '../../hooks/useProfile'
import CoachAnswer from '../CoachAnswer'
import CoachBubble from '../CoachBubble'

interface StudyPlanProps {
  username: string
  /** The plan waits until all games are analyzed. */
  isReady: boolean
}

/** The coach's plan for the next week, in the order of importance. */
export default function StudyPlan({ username, isReady }: StudyPlanProps) {
  const { plan, retry } = useStudyPlan(username, isReady)
  return (
    <CoachBubble label="Study plan">
      <h2 className="mb-2 font-bold">Your plan for this week</h2>
      {isReady ? (
        <CoachAnswer answer={plan} onRetry={retry} isOrdered />
      ) : (
        <p className="text-ink-muted">I will write your plan as soon as all games are analyzed.</p>
      )}
    </CoachBubble>
  )
}
