import type { CoachAnswer as Answer } from '../hooks/useCoach'

interface CoachAnswerProps {
  answer: Answer
  onRetry?: () => void
  /** Number the list: its order matters. */
  isOrdered?: boolean
}

/** What the coach has said so far, and whether more is coming. Lines that start with "- " become a list. */
export default function CoachAnswer({ answer, onRetry, isOrdered }: CoachAnswerProps) {
  const lines = answer.text.split('\n').filter((line) => line.trim())
  const items = lines.filter(isListItem)
  const listStart = items.length ? lines.findIndex(isListItem) : lines.length
  const before = lines.slice(0, listStart)
  const after = lines.slice(listStart).filter((line) => !isListItem(line))
  const List = isOrdered ? 'ol' : 'ul'
  return (
    <div className="space-y-2" aria-live="polite" aria-busy={answer.status === 'running'}>
      {before.map((line, index) => (
        <p key={index}>{line}</p>
      ))}
      {items.length > 0 && (
        <List className={`space-y-1 pl-5 marker:text-accent ${isOrdered ? 'list-decimal' : 'list-disc'}`}>
          {items.map((line, index) => (
            <li key={index}>{line.trim().slice(2)}</li>
          ))}
        </List>
      )}
      {after.map((line, index) => (
        <p key={index}>{line}</p>
      ))}
      {answer.status === 'running' && (
        <p role="status" className="flex items-center gap-2 text-sm text-ink-faint">
          <span
            className="size-3.5 animate-spin rounded-full border-2 border-ink-faint border-t-transparent"
            aria-hidden="true"
          />
          {answer.lookingUp ? 'Asking the engine…' : answer.text ? 'Writing…' : 'Thinking…'}
        </p>
      )}
      {answer.status === 'failed' && (
        <div role="alert" className="space-y-2">
          <p className="text-[#f0a858]">{answer.error}</p>
          {onRetry && (
            <button type="button" onClick={onRetry} className="cursor-pointer font-semibold underline hover:text-white">
              Try again
            </button>
          )}
        </div>
      )}
    </div>
  )
}

const isListItem = (line: string) => line.trim().startsWith('- ')
