import { useCallback, useEffect, useState } from 'react'
import { analyzeGame, type GameReview } from '../api'

export type AnalysisState =
  | { status: 'running'; done: number; total: number }
  | { status: 'done'; review: GameReview }
  | { status: 'failed'; message: string }

const STARTING: AnalysisState = { status: 'running', done: 0, total: 0 }

/** Analyze a game as soon as it is shown. Leaving the page stops the analysis. */
export function useAnalysis(gameId: string) {
  const [state, setState] = useState<AnalysisState>(STARTING)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    async function run() {
      setState(STARTING)
      let finished = false
      for await (const event of analyzeGame(gameId, controller.signal)) {
        if (event.name === 'progress') setState({ status: 'running', ...event.data })
        if (event.name === 'review') setState({ status: 'done', review: event.data })
        if (event.name === 'error') setState({ status: 'failed', message: event.data.detail })
        finished = event.name !== 'progress'
      }
      if (!finished) throw new Error('The analysis stopped before it was finished.')
    }

    run().catch((error: Error) => {
      if (!controller.signal.aborted) setState({ status: 'failed', message: error.message })
    })
    return () => controller.abort()
  }, [gameId, attempt])

  const retry = useCallback(() => setAttempt((count) => count + 1), [])
  return { state, retry }
}
