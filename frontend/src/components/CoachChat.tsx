import { useEffect, useRef, useState, type FormEvent } from 'react'
import type { ChatExchange } from '../hooks/useCoach'
import { moveLabel, type GameMove } from '../lib/pgn'
import CoachAnswer from './CoachAnswer'
import CoachBubble from './CoachBubble'

const SUGGESTIONS = ['What was my worst move, and why?', 'What was my opponent threatening?', 'What should I have played here?']
const MAX_LENGTH = 500

interface CoachChatProps {
  chat: ChatExchange[]
  moves: GameMove[]
  /** Questions are about this position. */
  currentPly: number
  onAsk: (question: string, ply: number) => void
  /** The coach needs the engine's analysis before it can answer. */
  isReady: boolean
}

/** Free questions about the game and the position on the board. */
export default function CoachChat({ chat, moves, currentPly, onAsk, isReady }: CoachChatProps) {
  const [draft, setDraft] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const endRef = useRef<HTMLDivElement>(null)

  const isAnswering = chat.at(-1)?.answer.status === 'running'
  const canAsk = isReady && !isAnswering
  const place = (ply: number) => (ply ? `after ${moveLabel(moves[ply - 1]!)}` : 'at the start')

  useEffect(() => {
    inputRef.current?.focus()
  }, [])
  // Braces matter: newer browsers return a promise here, which React would take for a clean-up function.
  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: 'nearest' })
  }, [chat])

  function submit(event: FormEvent) {
    event.preventDefault()
    const question = draft.trim()
    if (!question || !canAsk) return
    onAsk(question, currentPly)
    setDraft('')
  }

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto py-3" role="log" aria-label="Conversation with the coach">
        {chat.length === 0 && (
          <CoachBubble label="Coach">
            <p>
              {isReady
                ? 'Ask me anything about this game. I check my answers against the engine.'
                : 'I can answer as soon as the engine has analyzed the game.'}
            </p>
            {isReady && (
              <div className="mt-3 flex flex-col items-start gap-2">
                {SUGGESTIONS.map((question) => (
                  <button
                    key={question}
                    type="button"
                    onClick={() => onAsk(question, currentPly)}
                    className="cursor-pointer rounded-md bg-black/15 px-3 py-1.5 text-left text-sm text-ink-muted hover:bg-raised-hover hover:text-white"
                  >
                    {question}
                  </button>
                ))}
              </div>
            )}
          </CoachBubble>
        )}
        {chat.map(({ question, ply, answer }, index) => (
          <div key={index}>
            <div className="mt-2 ml-auto w-fit max-w-[80%] px-3 text-right">
              <p className="rounded-xl bg-[#4c6b35] px-4 py-2 text-left text-[15px] break-words">{question}</p>
              <p className="mt-0.5 text-xs text-ink-faint">{place(ply)}</p>
            </div>
            <CoachBubble label="Coach">
              <CoachAnswer answer={answer} onRetry={index === chat.length - 1 ? () => onAsk(question, ply) : undefined} />
            </CoachBubble>
          </div>
        ))}
        <div ref={endRef} />
      </div>
      <form onSubmit={submit} className="border-t border-white/5 p-3">
        <label htmlFor="question" className="mb-1 block text-xs text-ink-faint">
          About the position {place(currentPly)}
        </label>
        <div className="flex gap-2">
          <input
            id="question"
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            maxLength={MAX_LENGTH}
            autoComplete="off"
            placeholder="Ask the coach…"
            className="min-w-0 flex-1 rounded-md bg-raised px-3 py-2 text-[15px] placeholder:text-ink-faint focus:outline-2 focus:outline-accent"
          />
          <button
            type="submit"
            disabled={!canAsk || !draft.trim()}
            className="cursor-pointer rounded-md bg-accent px-4 font-semibold hover:bg-accent-hover disabled:cursor-default disabled:opacity-40"
          >
            Ask
          </button>
        </div>
      </form>
    </>
  )
}
