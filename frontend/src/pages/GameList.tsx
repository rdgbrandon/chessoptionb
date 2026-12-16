import { Link, useParams } from 'react-router'
import { playerGamesUrl, playerUrl, type GameListItem, type PlayerSummary } from '../api'
import { Failure, Loading } from '../components/Status'
import { useJson } from '../hooks/useJson'
import { capitalize, formatDate, formatResult, formatTimeControl } from '../lib/format'

const OUTCOME_BADGES = {
  win: { symbol: '+', color: 'bg-accent' },
  loss: { symbol: '–', color: 'bg-[#c23b33]' },
  draw: { symbol: '=', color: 'bg-[#7d7b78]' },
}

export default function GameList() {
  const { username = '' } = useParams()
  const games = useJson<GameListItem[]>(playerGamesUrl(username))

  return (
    <main className="mx-auto max-w-4xl p-3 sm:p-6">
      <nav className="mb-4">
        <Link to="/" className="text-sm font-semibold text-ink-muted hover:text-white">
          ← Another player
        </Link>
      </nav>
      {games.error ? (
        <Failure message={games.error} onRetry={games.retry} />
      ) : !games.data ? (
        <Loading label={`Loading ${username}’s games from Chess.com…`} />
      ) : (
        <>
          <PlayerHeader username={username} />
          {games.data.length === 0 ? (
            <p className="rounded-lg bg-panel p-10 text-center text-ink-muted">
              No standard chess games to review yet. Variants such as Chess960 are not supported.
            </p>
          ) : (
            <ul aria-label="Recent games" className="overflow-hidden rounded-lg bg-panel">
              {games.data.map((game) => (
                <GameRow key={game.id} game={game} username={username} />
              ))}
            </ul>
          )}
        </>
      )}
    </main>
  )
}

/** Avatar and ratings. The list stays usable without them, so a failure here is not reported. */
function PlayerHeader({ username }: { username: string }) {
  const { data: player, error } = useJson<PlayerSummary>(playerUrl(username))
  return (
    <header className="mb-4 flex min-h-16 flex-wrap items-center gap-x-4 gap-y-2">
      {player?.avatar && <img src={player.avatar} alt="" className="size-14 rounded" />}
      <div>
        <h1 className="text-2xl font-bold">{player?.username ?? username}</h1>
        <p className="flex min-h-5 flex-wrap gap-x-4 text-sm text-ink-muted">
          {!player && !error && <span role="status">Loading the ratings…</span>}
          {Object.entries(player?.ratings ?? {}).map(([timeClass, rating]) => (
            <span key={timeClass}>
              {capitalize(timeClass)} <strong className="text-ink">{rating}</strong>
            </span>
          ))}
        </p>
      </div>
      <Link
        to={`/players/${encodeURIComponent(username)}/profile`}
        className="ml-auto rounded-md bg-accent px-4 py-2 font-bold text-white hover:bg-accent-hover"
      >
        Profile and study plan
      </Link>
    </header>
  )
}

function GameRow({ game, username }: { game: GameListItem; username: string }) {
  const badge = OUTCOME_BADGES[game.outcome]
  return (
    <li className="border-b border-white/5 last:border-0">
      <Link
        to={`/players/${encodeURIComponent(username)}/games/${game.id}`}
        className="grid grid-cols-[auto_1fr] items-center gap-x-3 sm:grid-cols-[auto_1fr_auto] px-4 py-3 hover:bg-raised"
      >
        <span
          aria-hidden="true"
          className={`flex size-6 items-center justify-center rounded text-sm font-bold text-white ${badge.color}`}
        >
          {badge.symbol}
        </span>
        <span className="min-w-0">
          <span className="flex items-baseline gap-2">
            <span
              role="img"
              aria-label={`Played ${game.side}`}
              title={`Played ${game.side}`}
              className={`size-2.5 shrink-0 self-center rounded-sm border border-ink-faint ${game.side === 'white' ? 'bg-white' : 'bg-black'}`}
            />
            <span className="truncate font-semibold">{game.opponent}</span>
            <span className="text-sm text-ink-faint">({game.opponent_rating})</span>
          </span>
          <span className="block truncate text-sm text-ink-muted">{game.opening ?? 'Unknown opening'}</span>
        </span>
        <span className="col-start-2 text-sm sm:col-start-3 sm:text-right">
          <span className="mt-1 block font-semibold sm:mt-0">{formatResult(game.outcome, game.reason)}</span>
          <span className="block text-ink-faint">
            {capitalize(game.time_class)} {formatTimeControl(game.time_control)} · {formatDate(game.end_time)}
          </span>
          <span className="block text-ink-faint">Your rating: {game.rating}</span>
        </span>
      </Link>
    </li>
  )
}
