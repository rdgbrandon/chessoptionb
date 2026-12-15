import type { Player, Side } from '../lib/pgn'
import { pieces } from './pieces'

interface PlayerBarProps {
  player: Player
  side: Side
  isUser: boolean
}

export default function PlayerBar({ player, side, isUser }: PlayerBarProps) {
  const pawn = pieces[side === 'white' ? 'wP' : 'bP']
  return (
    <div className="flex h-10 items-center gap-2.5">
      <span className="size-8 rounded bg-[#8b8987] p-0.5" aria-hidden="true">
        {pawn?.()}
      </span>
      <span className="truncate text-sm font-semibold">{player.name}</span>
      {player.rating && <span className="text-sm text-ink-faint">({player.rating})</span>}
      {isUser && <span className="rounded bg-raised px-1.5 py-0.5 text-xs font-semibold text-ink-muted">You</span>}
    </div>
  )
}
