import type { Classification, MoveReview } from '../api'

interface ClassificationStyle {
  label: string
  /** Completes "Bxc4 …". */
  verdict: string
  /** Badge and square color. */
  color: string
  /** A lighter step of the same color that stays readable as text on the dark panel. */
  ink: string
  /** Worth pointing out in the move list and the graph. */
  notable: 'strong' | 'error' | null
}

export const CLASSIFICATIONS: Record<Classification, ClassificationStyle> = {
  brilliant: { label: 'Brilliant', verdict: 'is brilliant', color: '#1bb98c', ink: '#4fd8b0', notable: 'strong' },
  great: { label: 'Great', verdict: 'is a great move', color: '#5b8fc4', ink: '#8ab8e3', notable: 'strong' },
  best: { label: 'Best', verdict: 'is best', color: '#7fa650', ink: '#a9cd7c', notable: null },
  excellent: { label: 'Excellent', verdict: 'is excellent', color: '#7fa650', ink: '#a9cd7c', notable: null },
  good: { label: 'Good', verdict: 'is good', color: '#7d9a70', ink: '#aec3a3', notable: null },
  book: { label: 'Book', verdict: 'is a book move', color: '#a88865', ink: '#d3b592', notable: null },
  forced: { label: 'Forced', verdict: 'is forced', color: '#7d7b78', ink: '#c3c2c0', notable: null },
  inaccuracy: { label: 'Inaccuracy', verdict: 'is an inaccuracy', color: '#e5b92f', ink: '#f6d357', notable: 'error' },
  mistake: { label: 'Mistake', verdict: 'is a mistake', color: '#e08a2c', ink: '#f0a858', notable: 'error' },
  miss: { label: 'Miss', verdict: 'is a miss', color: '#c873c8', ink: '#e09fe0', notable: 'error' },
  blunder: { label: 'Blunder', verdict: 'is a blunder', color: '#d23a34', ink: '#f58078', notable: 'error' },
}

/** Whether the review points at another move: not for theory or a move without alternatives. */
export function hasBetterMove(review: MoveReview, playedUci: string): boolean {
  return review.best.uci !== playedUci && review.classification !== 'book' && review.classification !== 'forced'
}

/** One sentence that follows from the rules alone. The coach's explanation comes on top of this. */
export function describe(review: MoveReview, playedUci: string): string {
  switch (review.classification) {
    case 'book':
      return 'A known opening move.'
    case 'forced':
      return 'The only legal move.'
    case 'brilliant':
      return 'Gives up material, and it works.'
    case 'great':
      return 'The only good move here.'
  }
  if (!hasBetterMove(review, playedUci)) return 'The engine’s first choice.'
  return CLASSIFICATIONS[review.classification].notable === 'error'
    ? `The best move was ${review.best.san}.`
    : `The engine slightly prefers ${review.best.san}.`
}
