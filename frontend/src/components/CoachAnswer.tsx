import type { CoachAnswer as Answer } from '../hooks/useCoach'

interface CoachAnswerProps {
  answer: Answer
  onRetry?: () => void
}

/** What the coach has said so far, and whether more is coming. Lines that start with "- " become a list. */
export default function CoachAnswer({ answer, onRetry }: CoachAnswerProps) {
  const lines = answer.text.split('\n').filter((line) => line.trim())
  const paragraphs = lines.filter((line) => !isListItem(line))
  const items = lines.filter(isListItem)
  return (
    <div className="space-y-2" aria-live="polite" aria-busy={answer.status === 'running'}>
      {paragraphs.map((line, index) => (
        <p key={index}>{line}</p>
      ))}
      {items.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 marker:text-accent">
          {items.map((line, index) => (
            <li key={index}>{line.trim().slice(2)}</li>
          ))}
        </ul>
      )}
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
