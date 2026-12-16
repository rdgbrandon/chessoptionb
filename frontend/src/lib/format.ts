import type { Evaluation } from '../api'

const SECONDS_PER_DAY = 86400

/** Chess.com's time control codes in words: "600" -> "10 min", "180+2" -> "3 | 2". */
export function formatTimeControl(code: string): string {
  if (code.startsWith('1/')) {
    const days = Number(code.slice(2)) / SECONDS_PER_DAY
    return days === 1 ? '1 day' : `${days} days`
  }
  const [base = 0, increment = 0] = code.split('+').map(Number)
  if (increment) return base % 60 === 0 ? `${base / 60} | ${increment}` : `${base} sec | ${increment}`
  return base < 60 ? `${base} sec` : `${base / 60} min`
}

const REASONS: Record<string, string> = {
  checkmated: 'checkmate',
  resigned: 'resignation',
  timeout: 'timeout',
  abandoned: 'abandonment',
  agreed: 'agreement',
  repetition: 'repetition',
  stalemate: 'stalemate',
  insufficient: 'insufficient material',
  '50move': 'the 50-move rule',
  timevsinsufficient: 'timeout vs insufficient material',
}

const OUTCOMES = { win: 'Won', loss: 'Lost', draw: 'Drawn' }

/** ("win", "checkmated") -> "Won by checkmate". */
export function formatResult(outcome: keyof typeof OUTCOMES, reason: string): string {
  const how = REASONS[reason]
  return how ? `${OUTCOMES[outcome]} by ${how}` : OUTCOMES[outcome]
}

export function formatDate(epochSeconds: number): string {
  return new Date(epochSeconds * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

/** 25 -> "+25", -8 -> "−8" with a real minus sign. */
export function formatChange(change: number): string {
  return change === 0 ? '±0' : `${change > 0 ? '+' : '−'}${Math.abs(change)}`
}

export function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** "+3.85", "-0.40", "M3", "-M3", or "#" once the game has ended in mate. */
export function formatEvaluation({ cp, mate }: Pick<Evaluation, 'cp' | 'mate'>, digits = 2): string {
  if (mate !== null) return mate === 0 ? '#' : `${mate < 0 ? '-' : ''}M${Math.abs(mate)}`
  const pawns = ((cp ?? 0) / 100).toFixed(digits)
  return Number(pawns) === 0 ? (0).toFixed(digits) : `${Number(pawns) > 0 ? '+' : ''}${pawns}`
}
