import type { Classification } from '../api'
import { CLASSIFICATIONS } from '../lib/classification'

const SYMBOLS: Partial<Record<Classification, string>> = {
  brilliant: '!!',
  great: '!',
  inaccuracy: '?!',
  mistake: '?',
  blunder: '??',
}

/** Shapes on a 24 × 24 grid for the classes without a chess annotation symbol. */
const ICONS: Partial<Record<Classification, string>> = {
  best: 'M12 4.5l2.2 4.9 5.3.6-4 3.6 1.1 5.2L12 16.2l-4.6 2.6 1.1-5.2-4-3.6 5.3-.6z',
  excellent:
    'M5.5 10.5H8V18H5.5zM9.2 10.6L12.6 5c1.3.2 1.7 1.2 1.5 2.3l-.4 2.2h3.6c1 0 1.6.8 1.4 1.7l-1.2 5.3c-.2.9-.9 1.5-1.8 1.5H9.2z',
  good: 'M10 17.6l-4.9-4.9 1.9-1.9 3 3 7-7 1.9 1.9z',
  book: 'M4.5 6.5c2.6-.6 5-.3 7 1v10c-2-1.3-4.4-1.6-7-1zM19.5 6.5c-2.6-.6-5-.3-7 1v10c2-1.3 4.4-1.6 7-1z',
  forced: 'M5 10.5h8v-4l6 5.5-6 5.5v-4H5z',
  miss: 'M7.6 5.7L12 10.1l4.4-4.4 1.9 1.9L13.9 12l4.4 4.4-1.9 1.9L12 13.9l-4.4 4.4-1.9-1.9L10.1 12 5.7 7.6z',
}

interface ClassificationBadgeProps {
  classification: Classification
  className?: string
}

/** Round badge for a move class. Each class has its own symbol, so color is never the only cue. */
export default function ClassificationBadge({ classification, className = 'size-5' }: ClassificationBadgeProps) {
  const { label, color } = CLASSIFICATIONS[classification]
  const symbol = SYMBOLS[classification]
  // White is unreadable on yellow.
  const glyph = classification === 'inaccuracy' ? '#2b2a27' : '#fff'
  return (
    <svg viewBox="0 0 24 24" role="img" aria-label={label} className={`shrink-0 ${className}`}>
      <circle cx="12" cy="12" r="12" fill={color} />
      {symbol ? (
        <text
          x="12"
          y="12.5"
          textAnchor="middle"
          dominantBaseline="central"
          fontSize={symbol.length > 1 ? 14 : 17}
          fontWeight="800"
          fill={glyph}
        >
          {symbol}
        </text>
      ) : (
        <path d={ICONS[classification]} fill={glyph} />
      )}
    </svg>
  )
}
