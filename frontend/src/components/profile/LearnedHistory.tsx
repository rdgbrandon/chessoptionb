import type { Habit, LearnedSoFar, PlayerModel } from '../../api'
import { WEAKNESSES } from '../../lib/weaknesses'
import MonthChart from './MonthChart'
import Section from './Section'

const MAX_MONTHS = 24
/** One or two games say nothing about a month. */
const MIN_GAMES = 5
const MAX_HABITS = 6

/** What the coach has learned from all games, not only the latest ones: habits, and whether they change. */
export default function LearnedHistory({ history }: { history: LearnedSoFar }) {
  const { games, total, is_learning, model } = history
  // The total is known once the list of games is there.
  const isCounting = is_learning && total > 0
  return (
    <Section
      title="What your coach has learned"
      note={
        isCounting
          ? `Learned from ${games} of ${total} games. It goes on in the background, also when you leave this page.`
          : `Learned from ${games} ${games === 1 ? 'game' : 'games'}.`
      }
    >
      {isCounting && (
        <div className="mb-4 h-1.5 overflow-hidden rounded-full bg-raised">
          <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${(games / total) * 100}%` }} />
        </div>
      )}
      {model && <Changes model={model} />}
    </Section>
  )
}

function Changes({ model }: { model: PlayerModel }) {
  const months = model.months.filter(({ games }) => games >= MIN_GAMES).slice(-MAX_MONTHS)
  const allGames = model.all_time.results.games
  const recentGames = model.recent?.results.games ?? 0
  const hasBoth = recentGames > 0 && recentGames < allGames
  return (
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <table className="w-full text-sm">
        <caption className="sr-only">How often each error happens, over all games and in the last 30 days</caption>
        <thead>
          <tr className="text-left align-bottom text-ink-faint">
            <th scope="col" className="pb-2 font-normal">
              Errors per 10 games
            </th>
            <th scope="col" className="pb-2 pl-3 text-right font-normal">
              All {allGames}
            </th>
            {hasBoth && (
              <>
                <th scope="col" className="pb-2 pl-3 text-right font-normal">
                  Last 30 days
                </th>
                <th scope="col" className="pb-2 pl-3 font-normal">
                  <span className="sr-only">Change</span>
                </th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {model.habits.slice(0, MAX_HABITS).map((habit) => (
            <tr key={habit.weakness} className="border-t border-white/5">
              <th scope="row" className="py-1.5 text-left font-normal">
                {WEAKNESSES[habit.weakness]}
              </th>
              <td className="py-1.5 pl-3 text-right tabular-nums">{perTen(habit.count, allGames)}</td>
              {hasBoth && (
                <>
                  <td className="py-1.5 pl-3 text-right tabular-nums">{perTen(habit.recent_count, recentGames)}</td>
                  <td className="py-1.5 pl-3">
                    <Trend trend={habit.trend} />
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {months.length > 1 && (
        <div className="space-y-5">
          <MonthChart
            title="Pieces left hanging per game"
            bars={months.map(({ month, games, hanging_per_game }) => ({ month, games, value: hanging_per_game }))}
          />
          <MonthChart
            title="Blunders per game"
            bars={months.map(({ month, games, blunders_per_game }) => ({ month, games, value: blunders_per_game }))}
          />
          <p className="text-xs text-ink-faint">Months with fewer than {MIN_GAMES} games are left out.</p>
        </div>
      )}
    </div>
  )
}

const perTen = (count: number, games: number) => ((10 * count) / games).toFixed(1)

function Trend({ trend }: { trend: Habit['trend'] }) {
  if (trend === 'better') return <span className="text-[#9ccb74]">↓ Better</span>
  if (trend === 'worse') return <span className="text-[#f0a858]">↑ More often</span>
  return trend === 'steady' ? <span className="text-xs text-ink-faint">No clear change</span> : null
}
