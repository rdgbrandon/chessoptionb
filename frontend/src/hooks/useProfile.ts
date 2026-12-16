import { useCallback, useEffect, useState } from 'react'
import {
  askForStudyPlan,
  buildProfile,
  getJson,
  historyUrl,
  type LearnedSoFar,
  type PlayerProfile,
} from '../api'
import { follow, STARTING } from './useCoach'

export interface ProfileState {
  status: 'running' | 'done' | 'failed'
  /** Games analyzed so far, and how many there will be. */
  done: number
  total: number
  /** The statistics so far. Stays null if there are no games. */
  profile: PlayerProfile | null
  /** Why it failed. */
  error?: string
}

const LOADING: ProfileState = { status: 'running', done: 0, total: 0, profile: null }

/** The player's statistics. They fill up while the backend analyzes the games, which goes on if the page is left. */
export function useProfile(username: string) {
  const [state, setState] = useState(LOADING)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const update = (changes: Partial<ProfileState>) => {
      if (!controller.signal.aborted) setState((current) => ({ ...current, ...changes }))
    }

    async function run() {
      setState(LOADING)
      for (let before = -1, done = 0; done > before; ) {
        before = done
        for await (const { name, data } of buildProfile(username, controller.signal)) {
          if (name === 'progress') update(data)
          if (name === 'progress') done = data.done
          if (name === 'profile') update({ profile: data })
          if (name === 'done') return update({ status: 'done' })
          if (name === 'error') return update({ status: 'failed', error: data.detail })
        }
        // A host with a time limit ends the answer early. Analyzed games are kept, so ask again while that helps.
      }
      throw new Error('The analysis stopped before it was finished.')
    }

    run().catch((error: Error) => update({ status: 'failed', error: error.message }))
    return () => controller.abort()
  }, [username, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])
  return { ...state, retry }
}

/** The coach's plan for the next week. Asked for once the statistics are complete. */
export function useStudyPlan(username: string, coach: string, isReady: boolean) {
  const [plan, setPlan] = useState(STARTING)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!isReady) return
    const controller = new AbortController()
    void follow(askForStudyPlan(username, coach, controller.signal), controller.signal, setPlan)
    return () => controller.abort()
  }, [username, coach, isReady, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])
  return { plan, retry }
}

const POLL_MS = 10_000

/**
 * What the coach has learned from the player's older games. Learning takes long and goes on without this page, so it is
 * looked at every few seconds. Null until the first answer; the page works without it.
 */
export function useHistory(username: string, isReady: boolean): LearnedSoFar | null {
  const [history, setHistory] = useState<LearnedSoFar | null>(null)

  useEffect(() => {
    setHistory(null)
    if (!isReady) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function look() {
      try {
        const learned = await getJson<LearnedSoFar>(historyUrl(username), controller.signal)
        if (controller.signal.aborted) return
        setHistory(learned)
        if (!learned.is_learning) return
      } catch {
        if (controller.signal.aborted) return
      }
      timer = setTimeout(look, POLL_MS)
    }
    void look()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [username, isReady])

  return history
}
