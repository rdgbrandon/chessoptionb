import { Link, useParams } from 'react-router'
import type { LearnedSoFar, PlayerProfile } from '../api'
import BarList from '../components/profile/BarList'
import Highlights from '../components/profile/Highlights'
import LearnedHistory from '../components/profile/LearnedHistory'
import RatingChart from '../components/profile/RatingChart'
import ResultsTable, { ResultsLegend } from '../components/profile/ResultsTable'
import Section from '../components/profile/Section'
import StudyPlan from '../components/profile/StudyPlan'
import { Failure, Loading } from '../components/Status'
import { useHistory, useProfile } from '../hooks/useProfile'
import { capitalize, formatDate } from '../lib/format'
import { WEAKNESSES } from '../lib/weaknesses'

/** Openings with a single game say little. */
const MIN_OPENING_GAMES = 2
const MAX_OPENINGS = 8

export default function Profile() {
  const { username = '' } = useParams()
  const { status, done, total, profile, error, retry } = useProfile(username)
  const history = useHistory(username, status === 'done' && profile !== null)

  return (
    <main className="mx-auto max-w-5xl p-3 sm:p-6">
      <nav className="mb-4">
        <Link
          to={`/players/${encodeURIComponent(username)}`}
          className="text-sm font-semibold text-ink-muted hover:text-white"
        >
          ← {username}’s games
        </Link>
      </nav>
      <header className="mb-4">
        <h1 className="text-2xl font-bold">{username}’s profile</h1>
        {profile && (
          <p className="text-sm text-ink-muted">
            {profile.results.games} {profile.results.games === 1 ? 'game' : 'games'}, {formatDate(profile.first_game)} to{' '}
            {formatDate(profile.last_game)}
          </p>
        )}
      </header>

      {status === 'failed' && <Failure message={error!} onRetry={retry} />}
      {status === 'running' && (total ? <Progress done={done} total={total} /> : <Loading label="Loading the latest games…" />)}
      {status === 'done' && !profile && (
        <p className="rounded-lg bg-panel p-10 text-center text-ink-muted">
          No standard chess games to learn from yet. Variants such as Chess960 are not supported.
        </p>
      )}
      {profile && <Statistics profile={profile} history={history} username={username} isComplete={status === 'done'} />}
    </main>
  )
}

function Progress({ done, total }: { done: number; total: number }) {
  return (
    <div className="mb-3 rounded-lg bg-panel p-4">
      <p role="status" className="text-sm text-ink-muted">
        Learned from {done} of {total} games. The first time takes a few minutes; you can leave this page meanwhile.
      </p>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-raised">
        <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${(done / total) * 100}%` }} />
      </div>
    </div>
  )
}

interface StatisticsProps {
  profile: PlayerProfile
  /** Null until it is known. */
  history: LearnedSoFar | null
  username: string
  isComplete: boolean
}

function Statistics({ profile, history, username, isComplete }: StatisticsProps) {
  const { moves, clock, weaknesses, by_phase, errors_explained } = profile
  const trends = profile.ratings.filter((trend) => trend.points.length > 1)
  const openings = profile.by_opening.filter((row) => row.games >= MIN_OPENING_GAMES).slice(0, MAX_OPENINGS)
  return (
    <div className="space-y-3">
      <Highlights profile={profile} />
      <div className="rounded-lg bg-panel pt-2">
        <StudyPlan username={username} isReady={isComplete} />
      </div>

      {history && (history.model || history.is_learning) && <LearnedHistory history={history} />}

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <Section
          title="What goes wrong"
          note={`Found in ${errors_explained} of ${moves.errors} errors. The others are positional or need a deeper look.`}
        >
          {weaknesses.length ? (
            <BarList
              bars={weaknesses.map(({ weakness, count, games }) => ({
                label: WEAKNESSES[weakness],
                value: count,
                text: `${count}×`,
                detail: `in ${games} ${games === 1 ? 'game' : 'games'}`,
                action: history?.model?.examples[weakness]?.length && (
                  <Link
                    to={`/players/${encodeURIComponent(username)}/puzzles/${weakness}`}
                    aria-label={`Practice: ${WEAKNESSES[weakness]}`}
                    className="font-semibold text-ink-muted underline hover:text-white"
                  >
                    Practice
                  </Link>
                ),
              }))}
            />
          ) : (
            <p className="text-sm text-ink-muted">No pattern in these games.</p>
          )}
        </Section>

        <div className="space-y-3">
          <Section title="Errors by phase" note="Share of your moves that were inaccuracies, mistakes, misses or blunders.">
            <BarList
              bars={by_phase.map(({ phase, error_pct, blunders, accuracy }) => ({
                label: capitalize(phase),
                value: error_pct,
                text: `${error_pct}%`,
                detail: `${count(blunders, 'blunder')} · accuracy ${accuracy?.toFixed(1) ?? '–'}`,
              }))}
            />
          </Section>
          {clock && (
            <Section title="Errors by time left" note="The same share, with little and with enough time on the clock.">
              <BarList
                bars={[
                  { label: 'Under 10% of the clock', stats: clock.low },
                  { label: 'More time left', stats: clock.other },
                ].map(({ label, stats }) => ({
                  label,
                  value: stats.error_pct,
                  text: `${stats.error_pct}%`,
                  detail: `${stats.errors} of ${stats.moves} moves`,
                }))}
              />
            </Section>
          )}
        </div>
      </div>

      <Section title="Results">
        <ResultsLegend />
        <div className="mt-3 space-y-5">
          <ResultsTable
            caption="Color"
            rows={profile.by_color.map((row) => ({ ...row, label: capitalize(row.name) }))}
          />
          <ResultsTable
            caption="Time control"
            rows={profile.by_time_class.map((row) => ({ ...row, label: capitalize(row.name) }))}
          />
          {openings.length > 0 && (
            <ResultsTable
              caption="Most played openings"
              rows={openings.map((row) => ({ ...row, label: `${row.name} (${row.side})` }))}
            />
          )}
        </div>
      </Section>

      {trends.length > 0 && (
        <Section title="Rating" note="After each of these games.">
          <div className="grid gap-6 md:grid-cols-2">
            {trends.map((trend) => (
              <RatingChart key={trend.time_class} trend={trend} />
            ))}
          </div>
        </Section>
      )}
    </div>
  )
}

const count = (number: number, noun: string) => `${number} ${noun}${number === 1 ? '' : 's'}`
