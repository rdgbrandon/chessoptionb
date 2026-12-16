import { Link, useParams } from 'react-router'
import { FEATURES_URL, gameUrl, type Features, type GameDetail } from '../api'
import GameViewer from '../components/GameViewer'
import { Failure, Loading } from '../components/Status'
import { useAnalysis } from '../hooks/useAnalysis'
import { useJson } from '../hooks/useJson'
import { capitalize, formatDate, formatTimeControl } from '../lib/format'

export default function GameReview() {
  const { username = '', gameId = '' } = useParams()
  const { data: game, error, retry } = useJson<GameDetail>(gameUrl(gameId))
  const { data: features } = useJson<Features>(FEATURES_URL)
  const analysis = useAnalysis(gameId)

  const backLink = (
    <Link
      to={`/players/${encodeURIComponent(username)}`}
      className="text-sm font-semibold text-ink-muted hover:text-white"
    >
      ← {username}’s games
    </Link>
  )

  if (error) {
    return (
      <main className="p-6 text-center">
        <Failure message={error} onRetry={retry} />
        {backLink}
      </main>
    )
  }
  if (!game) return <Loading label="Loading the game…" />

  return (
    <GameViewer
      gameId={gameId}
      pgn={game.pgn}
      username={username}
      analysis={analysis.state}
      onRetryAnalysis={analysis.retry}
      hasHumanModel={features?.human_model}
      header={
        <>
          {backLink}
          <h1 className="mt-1 text-base font-bold">{game.opening ?? 'Game review'}</h1>
          <p className="text-sm text-ink-faint">
            {capitalize(game.time_class)} {formatTimeControl(game.time_control)} · {formatDate(game.end_time)} ·{' '}
            <a href={game.url} target="_blank" rel="noreferrer" className="underline hover:text-white">
              Chess.com
            </a>
          </p>
        </>
      }
    />
  )
}
