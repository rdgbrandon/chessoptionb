import { useState, type MouseEvent } from 'react'
import type { GameReview } from '../api'
import { CLASSIFICATIONS } from '../lib/classification'
import { formatEvaluation } from '../lib/format'
import type { GameMove } from '../lib/pgn'

const WIDTH = 480
const HEIGHT = 76
/** Keeps dots at the edges fully visible. */
const PAD = 7
const MIDDLE = HEIGHT / 2
const SURFACE = '#302f2c'

interface EvalGraphProps {
  moves: GameMove[]
  review: GameReview
  currentPly: number
  onSelect: (ply: number) => void
}

/**
 * White's chance to win after every move. Strong moves are diamonds and errors
 * are circles; inaccuracies are left to the move list to keep the graph calm.
 */
export default function EvalGraph({ moves, review, currentPly, onSelect }: EvalGraphProps) {
  const [hoveredPly, setHoveredPly] = useState<number | null>(null)
  const evaluations = [review.start, ...review.moves.map((move) => move.evaluation)]
  const lastPly = moves.length

  const x = (ply: number) => PAD + (ply / lastPly) * (WIDTH - 2 * PAD)
  const y = (ply: number) => HEIGHT - PAD - (evaluations[ply]!.win_pct / 100) * (HEIGHT - 2 * PAD)
  const line = evaluations.map((_, ply) => `${x(ply).toFixed(1)},${y(ply).toFixed(1)}`).join(' ')
  const area = `${x(0)},${MIDDLE} ${line} ${x(lastPly)},${MIDDLE}`

  function plyAt(event: MouseEvent<SVGSVGElement>): number {
    const box = event.currentTarget.getBoundingClientRect()
    const position = ((event.clientX - box.left) / box.width) * WIDTH
    const ply = Math.round(((position - PAD) / (WIDTH - 2 * PAD)) * lastPly)
    return Math.min(Math.max(ply, 0), lastPly)
  }

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="Evaluation after every move. The move list below has the same information."
        className="block w-full cursor-pointer rounded"
        style={{ backgroundColor: SURFACE }}
        onMouseMove={(event) => setHoveredPly(plyAt(event))}
        onMouseLeave={() => setHoveredPly(null)}
        onClick={(event) => onSelect(plyAt(event))}
      >
        <clipPath id="white-ahead">
          <rect width={WIDTH} height={MIDDLE} />
        </clipPath>
        <clipPath id="black-ahead">
          <rect y={MIDDLE} width={WIDTH} height={MIDDLE} />
        </clipPath>
        <polygon points={area} fill="#fff" opacity="0.42" clipPath="url(#white-ahead)" />
        <polygon points={area} fill="#fff" opacity="0.16" clipPath="url(#black-ahead)" />
        <line x1="0" x2={WIDTH} y1={MIDDLE} y2={MIDDLE} stroke="#55534f" />
        <polyline points={line} fill="none" stroke="#d9d8d6" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        <line x1={x(currentPly)} x2={x(currentPly)} y1="0" y2={HEIGHT} stroke="#fff" opacity="0.6" />
        {hoveredPly !== null && (
          <line x1={x(hoveredPly)} x2={x(hoveredPly)} y1="0" y2={HEIGHT} stroke="#fff" opacity="0.35" />
        )}
        {review.moves.map(({ ply, classification }) => {
          const { color, notable } = CLASSIFICATIONS[classification]
          if (!notable || classification === 'inaccuracy') return null
          const size = ply === currentPly ? 6 : 4.2
          const dot = { fill: color, stroke: SURFACE, strokeWidth: 1.5 }
          return notable === 'strong' ? (
            <rect
              key={ply}
              x={x(ply) - size}
              y={y(ply) - size}
              width={2 * size}
              height={2 * size}
              transform={`rotate(45 ${x(ply)} ${y(ply)})`}
              {...dot}
            />
          ) : (
            <circle key={ply} cx={x(ply)} cy={y(ply)} r={size} {...dot} />
          )
        })}
      </svg>
      {hoveredPly !== null && (
        <GraphTooltip
          move={moves[hoveredPly - 1]}
          evaluation={formatEvaluation(evaluations[hoveredPly]!)}
          label={hoveredPly > 0 ? CLASSIFICATIONS[review.moves[hoveredPly - 1]!.classification].label : undefined}
          position={x(hoveredPly) / WIDTH}
        />
      )}
    </div>
  )
}

interface GraphTooltipProps {
  move?: GameMove
  evaluation: string
  label?: string
  /** 0 at the left edge of the graph, 1 at the right edge. */
  position: number
}

function GraphTooltip({ move, evaluation, label, position }: GraphTooltipProps) {
  return (
    <div
      role="tooltip"
      className="pointer-events-none absolute top-full z-10 mt-1 rounded bg-[#1b1a18] px-2 py-1 text-xs whitespace-nowrap shadow-lg"
      // Shifting by its own share of the width keeps the tooltip inside the graph.
      style={{ left: `${position * 100}%`, transform: `translateX(-${position * 100}%)` }}
    >
      <strong>{evaluation}</strong>{' '}
      <span className="text-ink-muted">
        {move ? `${move.moveNumber}${move.side === 'white' ? '.' : '…'} ${move.san} · ${label}` : 'Start'}
      </span>
    </div>
  )
}
