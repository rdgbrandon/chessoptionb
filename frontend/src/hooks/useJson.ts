import { useCallback, useEffect, useState } from 'react'
import { getJson } from '../api'

interface JsonState<T> {
  data: T | null
  error: string | null
}

const LOADING = { data: null, error: null }

/** Load a JSON resource. It is loading while both `data` and `error` are null. */
export function useJson<T>(path: string) {
  const [state, setState] = useState<JsonState<T>>(LOADING)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setState(LOADING)
    getJson<T>(path, controller.signal).then(
      (data) => setState({ data, error: null }),
      (error: Error) => {
        if (!controller.signal.aborted) setState({ data: null, error: error.message })
      },
    )
    return () => controller.abort()
  }, [path, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])
  return { ...state, retry }
}
