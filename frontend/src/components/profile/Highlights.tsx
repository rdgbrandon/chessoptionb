import type { PlayerProfile } from '../../api'
import { capitalize, formatChange } from '../../lib/format'

/** The four numbers that sum up the profile. */
export default function Highlights({ profile }: { profile: PlayerProfile }) {
  const { results, ratings, blunders_per_game } = profile
  const trend = ratings[0]
  return (
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Tile label="Score" value={`${results.score_pct}%`} detail={`${results.wins} won · ${results.draws} drawn · ${results.losses} lost`} />
      <Tile label="Approximate accuracy" value={results.accuracy?.toFixed(1) ?? '–'} detail="Average per game" />
      <Tile label="Blunders per game" value={blunders_per_game.toFixed(1)} detail={`${profile.moves.blunders} in total`} />
      {trend && (
        <Tile
          label={`${capitalize(trend.time_class)} rating`}
          value={String(trend.points.at(-1)!.rating)}
          detail={trend.points.length > 1 ? `${formatChange(trend.change)} over ${trend.points.length} games` : 'From 1 game'}
        />
      )}
    </dl>
  )
}

function Tile({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <div className="rounded-lg bg-panel p-4">
      <dt className="text-sm text-ink-muted">{label}</dt>
      <dd>
        <span className="block text-3xl font-bold">{value}</span>
        <span className="text-sm text-ink-faint">{detail}</span>
      </dd>
    </div>
  )
}
