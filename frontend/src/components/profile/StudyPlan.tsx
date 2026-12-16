import { Speaker, useCoaches } from '../../hooks/useCoaches'
import { useStudyPlan } from '../../hooks/useProfile'
import CoachAnswer from '../CoachAnswer'
import CoachBubble from '../CoachBubble'
import CoachPicker from '../CoachPicker'

interface StudyPlanProps {
  username: string
  /** The plan waits until all games are analyzed. */
  isReady: boolean
}

/** The coach's plan for the next week, in the order of importance. */
export default function StudyPlan({ username, isReady }: StudyPlanProps) {
  const { current, choose, isReady: isCoachReady } = useCoaches()
  const { plan, retry } = useStudyPlan(username, current.id, isReady && isCoachReady)
  return (
    <Speaker value={current}>
      <CoachBubble label="Study plan">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-bold">Your plan for this week</h2>
          <CoachPicker label="Coach for the plan" coach={current} onChange={choose} />
        </div>
        {isReady ? (
          <CoachAnswer answer={plan} onRetry={retry} isOrdered />
        ) : (
          <p className="text-ink-muted">I will write your plan as soon as all games are analyzed.</p>
        )}
      </CoachBubble>
    </Speaker>
  )
}
