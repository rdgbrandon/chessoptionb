import type { ReactNode } from 'react'
import type { GameNavigation } from '../hooks/useGameNavigation'

interface NavigationControlsProps {
  navigation: GameNavigation
  totalPlies: number
  onFlip: () => void
}

interface ControlProps {
  label: string
  onClick: () => void
  disabled?: boolean
  primary?: boolean
  children: ReactNode
}

function Control({ label, onClick, disabled, primary, children }: ControlProps) {
  const color = primary ? 'bg-accent hover:bg-accent-hover text-white' : 'bg-raised hover:bg-raised-hover text-ink-muted'
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      disabled={disabled}
      className={`flex h-12 flex-1 cursor-pointer items-center justify-center rounded-md disabled:cursor-default disabled:opacity-40 ${color}`}
    >
      <svg viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {children}
      </svg>
    </button>
  )
}

export default function NavigationControls({ navigation, totalPlies, onFlip }: NavigationControlsProps) {
  const atStart = navigation.ply === 0
  const atEnd = navigation.ply === totalPlies
  return (
    <div className="flex gap-2">
      <Control label="Flip board" onClick={onFlip}>
        <path d="M8 20V5M4 9l4-4 4 4M16 4v15M12 15l4 4 4-4" strokeWidth="2.4" />
      </Control>
      <Control label="First position" onClick={navigation.first} disabled={atStart}>
        <path d="M6 5v14M18 5l-7 7 7 7" />
      </Control>
      <Control label="Previous move" onClick={navigation.previous} disabled={atStart}>
        <path d="M15 5l-7 7 7 7" />
      </Control>
      <Control label="Next move" onClick={navigation.next} disabled={atEnd} primary>
        <path d="M9 5l7 7-7 7" />
      </Control>
      <Control label="Last position" onClick={navigation.last} disabled={atEnd}>
        <path d="M18 5v14M6 5l7 7-7 7" />
      </Control>
    </div>
  )
}
