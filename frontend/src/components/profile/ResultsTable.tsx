import type { Results } from '../../api'
import { RESULT_COLORS } from '../../lib/colors'

export interface ResultsRow extends Results {
  label: string
}

const PARTS = [
  { key: 'wins', name: 'won', label: 'Won' },
  { key: 'draws', name: 'drawn', label: 'Drawn' },
  { key: 'losses', name: 'lost', label: 'Lost' },
] as const

/** Games, results and accuracy per group. The bar shows the same three numbers that stand next to it. */
export default function ResultsTable({ caption, rows }: { caption: string; rows: ResultsRow[] }) {
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">{caption}</caption>
      <thead className="text-left text-ink-faint">
        <tr>
          <th scope="col" className="pb-1 font-normal">
            {caption}
          </th>
          <th scope="col" className="pb-1 pl-3 text-right font-normal">
            Games
          </th>
          <th scope="col" className="w-2/5 pb-1 pl-4 font-normal">
            Won, drawn, lost
          </th>
          <th scope="col" className="pb-1 pl-3 text-right font-normal">
            Score
          </th>
          <th scope="col" className="hidden pb-1 pl-3 text-right font-normal sm:table-cell">
            Accuracy
          </th>
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {rows.map((row) => (
          <tr key={row.label} className="border-t border-white/5">
            <th scope="row" className="py-2 text-left font-semibold">
              {row.label}
            </th>
            <td className="pl-3 text-right">{row.games}</td>
            <td className="pl-4">
              <span className="flex items-center gap-2">
                <span className="flex h-2 flex-1 gap-0.5" aria-hidden="true">
                  {PARTS.filter(({ key }) => row[key] > 0).map(({ key, name }) => (
                    <span
                      key={key}
                      title={`${row[key]} ${name}`}
                      className="first:rounded-l-full last:rounded-r-full"
                      style={{ flexGrow: row[key], backgroundColor: RESULT_COLORS[key] }}
                    />
                  ))}
                </span>
                <span className="w-16 text-right text-ink-muted">
                  {row.wins}–{row.draws}–{row.losses}
                </span>
              </span>
            </td>
            <td className="pl-3 text-right font-semibold">{row.score_pct}%</td>
            <td className="hidden pl-3 text-right text-ink-muted sm:table-cell">{row.accuracy?.toFixed(1) ?? '–'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function ResultsLegend() {
  return (
    <p className="flex gap-4 text-sm text-ink-muted" aria-hidden="true">
      {PARTS.map(({ key, label }) => (
        <span key={key} className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm" style={{ backgroundColor: RESULT_COLORS[key] }} />
          {label}
        </span>
      ))}
    </p>
  )
}
