import { useCallback, useEffect, useRef, useState } from 'react'
import { askCoach, type CoachEvent, type KeyMoment, type Side } from '../api'

export interface CoachAnswer {
  status: 'running' | 'done' | 'failed'
  text: string
  /** The coach is asking the engine about a position. */
  lookingUp: boolean
  /** Why it failed. */
  error?: string
  /** Comes with a game summary, ahead of the text. */
  moments?: KeyMoment[]
}

export interface ChatExchange {
  question: string
  /** The position on the board when the question was asked. */
  ply: number
  answer: CoachAnswer
}

export interface CoachState {
  summary: CoachAnswer
  retrySummary: () => void
  /** Explanations by ply. */
  explanations: Record<number, CoachAnswer>
  explain: (ply: number) => void
  chat: ChatExchange[]
  ask: (question: string, ply: number) => void
}

export const STARTING: CoachAnswer = { status: 'running', text: '', lookingUp: false }
/** Earlier questions sent along with a new one. */
const CHAT_MEMORY = 3

/** Follow one answer from its first event to its last. An aborted answer reports nothing more. */
export async function follow(
  events: AsyncIterable<CoachEvent>,
  signal: AbortSignal,
  onChange: (answer: CoachAnswer) => void,
): Promise<void> {
  let answer = STARTING
  const update = (changes: Partial<CoachAnswer>) => {
    answer = { ...answer, ...changes }
    if (!signal.aborted) onChange(answer)
  }
  update({})
  try {
    for await (const { name, data } of events) {
      if (name === 'moments') update({ moments: data })
      if (name === 'text') update({ text: answer.text + data.text, lookingUp: false })
      if (name === 'reset') update({ text: '' })
      if (name === 'lookup') update({ lookingUp: true })
      if (name === 'done') update({ status: 'done', lookingUp: false })
      if (name === 'error') update({ status: 'failed', error: data.detail, lookingUp: false })
    }
    if (answer.status === 'running') throw new Error('The coach stopped in the middle of the answer.')
  } catch (error) {
    update({ status: 'failed', error: (error as Error).message, lookingUp: false })
  }
}

/** The coach's words about one game. The summary is asked for as soon as the game is analyzed. */
export function useCoach(gameId: string, side: Side, isAnalyzed: boolean): CoachState {
  const [summary, setSummary] = useState(STARTING)
  const [explanations, setExplanations] = useState<Record<number, CoachAnswer>>({})
  const [chat, setChat] = useState<ChatExchange[]>([])
  const [summaryAttempt, setSummaryAttempt] = useState(0)

  // Leaving the game stops every answer that is still on its way.
  const open = useRef<AbortController>(null)
  useEffect(() => {
    const controller = new AbortController()
    open.current = controller
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!isAnalyzed) return
    const controller = new AbortController()
    const { signal } = controller
    void follow(askCoach(gameId, { path: 'summary', body: { side } }, signal), signal, setSummary)
    return () => controller.abort()
  }, [gameId, side, isAnalyzed, summaryAttempt])

  const retrySummary = useCallback(() => setSummaryAttempt((count) => count + 1), [])

  const explain = useCallback(
    (ply: number) => {
      const { signal } = open.current!
      void follow(askCoach(gameId, { path: `moves/${ply}/explain`, body: { side } }, signal), signal, (answer) =>
        setExplanations((current) => ({ ...current, [ply]: answer })),
      )
    },
    [gameId, side],
  )

  function ask(question: string, ply: number) {
    // A failed answer makes room for the next try.
    const kept = chat.filter(({ answer }) => answer.status !== 'failed')
    const answered = kept.filter(({ answer }) => answer.status === 'done')
    const earlier = answered.slice(-CHAT_MEMORY).flatMap(({ question, answer }) => [
      { role: 'user' as const, content: question },
      { role: 'assistant' as const, content: answer.text },
    ])
    const turns = [...earlier, { role: 'user' as const, content: question }]
    const { signal } = open.current!
    void follow(askCoach(gameId, { path: 'chat', body: { side, ply, turns } }, signal), signal, (answer) =>
      setChat([...kept, { question, ply, answer }]),
    )
  }

  return { summary, retrySummary, explanations, explain, chat, ask }
}
