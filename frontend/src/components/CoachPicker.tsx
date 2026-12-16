import { Link } from 'react-router'
import type { Coach } from '../api'
import { useCoaches } from '../hooks/useCoaches'
import CoachAvatar from './CoachAvatar'

interface CoachPickerProps {
  /** What the coach is chosen for, for screen readers. */
  label: string
  coach: Coach
  onChange: (id: string) => void
}

/** Switch to another coach, or go and create one. */
export default function CoachPicker({ label, coach, onChange }: CoachPickerProps) {
  const { coaches, isReady } = useCoaches()
  return (
    <div className="flex items-center gap-2 text-sm">
      <CoachAvatar avatar={coach.avatar} className="size-7" />
      <select
        aria-label={label}
        aria-busy={!isReady}
        value={coach.id}
        onChange={(event) => onChange(event.target.value)}
        className="max-w-40 min-w-0 cursor-pointer truncate rounded-md bg-raised px-2 py-1.5 font-semibold hover:bg-raised-hover"
      >
        {coaches.map(({ id, name }) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
        {!isReady && <option disabled>Loading the others…</option>}
      </select>
      <Link to="/coaches" className="font-semibold text-ink-muted underline hover:text-white">
        All coaches
      </Link>
    </div>
  )
}
