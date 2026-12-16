import { useCallback, useEffect, useState } from 'react'
import { askForStudyPlan, buildProfile, type PlayerProfile } from '../api'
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
export function useStudyPlan(username: string, isReady: boolean) {
  const [plan, setPlan] = useState(STARTING)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!isReady) return
    const controller = new AbortController()
    void follow(askForStudyPlan(username, controller.signal), controller.signal, setPlan)
    return () => controller.abort()
  }, [username, isReady, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])
  return { plan, retry }
}
