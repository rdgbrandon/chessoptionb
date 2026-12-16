import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { coachesUrl, getJson, type Coach } from '../api'
import { DEFAULT_COACH, loadMemory, saveMemory, type CoachMemory } from '../lib/coaches'

export interface Coaches {
  /** The presets, then the user's own ones. */
  coaches: Coach[]
  /** False until the backend has told who there is. */
  isReady: boolean
  /** Why the list could not be loaded. The default coach is there all the same. */
  error: string | null
  retry: () => void
  /** The coach for new reviews and the study plan. */
  current: Coach
  choose: (id: string) => void
  /** The coach of one review: the one it was made with, or else the current one. */
  coachOf: (gameId: string) => Coach
  chooseFor: (gameId: string, id: string) => void
  /** Add a created coach, or put the new version in the place of the old one. */
  keep: (coach: Coach) => void
}

const nothing = () => {}
const CoachesContext = createContext<Coaches>({
  coaches: [DEFAULT_COACH],
  isReady: true,
  error: null,
  retry: nothing,
  current: DEFAULT_COACH,
  choose: nothing,
  coachOf: () => DEFAULT_COACH,
  chooseFor: nothing,
  keep: nothing,
})

export const useCoaches = () => useContext(CoachesContext)

/** Knows all coaches of this user and which one talks where. The choice is kept in the browser. */
export function CoachesProvider({ children }: { children: ReactNode }) {
  const [memory, setMemory] = useState<CoachMemory>(loadMemory)
  const [loaded, setLoaded] = useState<Coach[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => saveMemory(memory), [memory])
  useEffect(() => {
    const controller = new AbortController()
    getJson<Coach[]>(coachesUrl(loadMemory().own), controller.signal).then(
      (coaches) => {
        setLoaded(coaches)
        setError(null)
      },
      (problem: Error) => {
        if (!controller.signal.aborted) setError(problem.message)
      },
    )
    return () => controller.abort()
  }, [attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])
  const choose = useCallback((id: string) => setMemory((before) => ({ ...before, current: id })), [])
  const chooseFor = useCallback(
    (gameId: string, id: string) =>
      setMemory((before) => ({ ...before, byGame: { ...before.byGame, [gameId]: id } })),
    [],
  )
  const keep = useCallback((coach: Coach) => {
    setLoaded((before) => {
      const others = before ?? [DEFAULT_COACH]
      return others.some(({ id }) => id === coach.id)
        ? others.map((other) => (other.id === coach.id ? coach : other))
        : [...others, coach]
    })
    if (coach.created_by === 'prompt') {
      setMemory((before) => ({ ...before, own: [...new Set([...before.own, coach.id])] }))
    }
  }, [])

  const value = useMemo(() => {
    const coaches = loaded ?? [DEFAULT_COACH]
    const find = (id: string | undefined) => coaches.find((coach) => coach.id === id)
    const current = find(memory.current) ?? DEFAULT_COACH
    return {
      coaches,
      isReady: loaded !== null || error !== null,
      error,
      retry,
      current,
      choose,
      coachOf: (gameId: string) => find(memory.byGame[gameId]) ?? current,
      chooseFor,
      keep,
    }
  }, [loaded, error, memory, retry, choose, chooseFor, keep])
  return <CoachesContext value={value}>{children}</CoachesContext>
}

const SpeakerContext = createContext<Coach>(DEFAULT_COACH)

/** The coach whose words are shown below this point. */
export const Speaker = SpeakerContext
export const useSpeaker = () => useContext(SpeakerContext)
