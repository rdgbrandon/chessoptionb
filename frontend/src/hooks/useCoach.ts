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

/**
 * The words of one coach about one game. The summary is asked for as soon as the game is analyzed and the coach is
 * known. Every coach has their own explanations and conversation, which are still there when the user returns to them.
 */
export function useCoach(gameId: string, side: Side, coach: string, isReady: boolean): CoachState {
  const [summary, setSummary] = useState(STARTING)
  const [explanationsBy, setExplanationsBy] = useState<Record<string, Record<number, CoachAnswer>>>({})
  const [chatBy, setChatBy] = useState<Record<string, ChatExchange[]>>({})
  const explanations = explanationsBy[coach] ?? {}
  const chat = chatBy[coach] ?? []
  const [summaryAttempt, setSummaryAttempt] = useState(0)

  // Leaving the game stops every answer that is still on its way.
  const open = useRef<AbortController>(null)
  useEffect(() => {
    const controller = new AbortController()
    open.current = controller
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!isReady) return
    const controller = new AbortController()
    const { signal } = controller
    void follow(askCoach(gameId, { path: 'summary', body: { side, coach } }, signal), signal, setSummary)
    return () => controller.abort()
  }, [gameId, side, coach, isReady, summaryAttempt])

  const retrySummary = useCallback(() => setSummaryAttempt((count) => count + 1), [])

  const explain = useCallback(
    (ply: number) => {
      const { signal } = open.current!
      void follow(askCoach(gameId, { path: `moves/${ply}/explain`, body: { side, coach } }, signal), signal, (answer) =>
        setExplanationsBy((all) => ({ ...all, [coach]: { ...all[coach], [ply]: answer } })),
      )
    },
    [gameId, side, coach],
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
    void follow(askCoach(gameId, { path: 'chat', body: { side, coach, ply, turns } }, signal), signal, (answer) =>
      setChatBy((all) => ({ ...all, [coach]: [...kept, { question, ply, answer }] })),
    )
  }

  return { summary, retrySummary, explanations, explain, chat, ask }
}
