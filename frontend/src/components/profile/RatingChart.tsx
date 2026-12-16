import { useState, type MouseEvent } from 'react'
import type { RatingTrend } from '../../api'
import { RATING } from '../../lib/colors'
import { capitalize, formatChange, formatDate } from '../../lib/format'

const WIDTH = 480
const HEIGHT = 110
const PAD = 8
/** A smaller range would make a few points look like a landslide. */
const MIN_RANGE = 50
const SURFACE = '#262522'

/** The rating after each game of one time class. Games are evenly spaced, whatever the time between them. */
export default function RatingChart({ trend }: { trend: RatingTrend }) {
  const [hovered, setHovered] = useState<number | null>(null)
  const { points, change, time_class } = trend
  const ratings = points.map((point) => point.rating)
  const lowest = Math.min(...ratings)
  const highest = Math.max(...ratings)
  const range = Math.max(highest - lowest, MIN_RANGE)
  const bottom = (highest + lowest - range) / 2

  const x = (index: number) => PAD + (index / (points.length - 1)) * (WIDTH - 2 * PAD)
  const y = (rating: number) => HEIGHT - PAD - ((rating - bottom) / range) * (HEIGHT - 2 * PAD)
  const last = points.length - 1
  const marked = hovered ?? last

  function pointAt(event: MouseEvent<SVGSVGElement>): number {
    const box = event.currentTarget.getBoundingClientRect()
    const position = (((event.clientX - box.left) / box.width) * WIDTH - PAD) / (WIDTH - 2 * PAD)
    return Math.min(Math.max(Math.round(position * last), 0), last)
  }

  return (
    <figure>
      <figcaption className="flex items-baseline justify-between gap-3 text-sm">
        <span className="font-semibold">{capitalize(time_class)}</span>
        <span className="text-ink-muted">
          {ratings[0]} → <strong className="text-ink">{ratings[last]}</strong> ({formatChange(change)})
        </span>
      </figcaption>
      <div className="relative mt-1">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`${capitalize(time_class)} rating over ${points.length} games: from ${ratings[0]} to ${ratings[last]}, between ${lowest} and ${highest}.`}
          className="block w-full"
          onMouseMove={(event) => setHovered(pointAt(event))}
          onMouseLeave={() => setHovered(null)}
        >
          {[...new Set([lowest, highest])].map((rating) => (
            <line key={rating} x1="0" x2={WIDTH} y1={y(rating)} y2={y(rating)} stroke="#3a3936" />
          ))}
          {hovered !== null && <line x1={x(hovered)} x2={x(hovered)} y1="0" y2={HEIGHT} stroke="#fff" opacity="0.35" />}
          <polyline
            points={points.map(({ rating }, index) => `${x(index).toFixed(1)},${y(rating).toFixed(1)}`).join(' ')}
            fill="none"
            stroke={RATING}
            strokeWidth="2"
            strokeLinejoin="round"
            strokeLinecap="round"
          />
          <circle cx={x(marked)} cy={y(ratings[marked]!)} r="5" fill={RATING} stroke={SURFACE} strokeWidth="2" />
        </svg>
        {hovered !== null && (
          <p
            role="tooltip"
            className="pointer-events-none absolute top-full z-10 mt-1 rounded bg-[#1b1a18] px-2 py-1 text-xs whitespace-nowrap shadow-lg"
            // Shifting by its own share of the width keeps the tooltip inside the chart.
            style={{
              left: `${(x(hovered) / WIDTH) * 100}%`,
              transform: `translateX(-${(x(hovered) / WIDTH) * 100}%)`,
            }}
          >
            <strong>{ratings[hovered]}</strong> <span className="text-ink-muted">{formatDate(points[hovered]!.end_time)}</span>
          </p>
        )}
      </div>
      <p className="mt-1 flex justify-between text-xs text-ink-faint" aria-hidden="true">
        <span>{formatDate(points[0]!.end_time)}</span>
        <span>
          Lowest {lowest} · Highest {highest}
        </span>
        <span>{formatDate(points[last]!.end_time)}</span>
      </p>
    </figure>
  )
}
