import type { Coach, CoachText, Focus } from '../api'

/** Everybody's coach until they choose another one. The backend knows the same one under this id. */
export const DEFAULT_COACH: Coach = {
  id: 'maren',
  created_by: 'preset',
  source_prompt: '',
  name: 'Coach Maren',
  tagline: 'Friendly and to the point',
  voice: ['friendly', 'concrete'],
  teaching_style: 'direct',
  focus: [],
  verbosity: 'medium',
  humor: 'none',
  catchphrases: [],
  avatar: {
    skin: '#d9a27e',
    face: 'oval',
    hair_style: 'bun',
    hair_color: '#4a3326',
    glasses: true,
    beard: false,
    outfit_color: '#2f6f73',
    accessory: 'scarf',
  },
}

export const TEACHING_STYLES: Record<CoachText['teaching_style'], string> = {
  socratic: 'Asks before telling',
  direct: 'Says it plainly',
  encouraging: 'Builds you up',
  strict: 'Demands more',
}
export const VERBOSITIES: Record<CoachText['verbosity'], string> = { short: 'Short', medium: 'Medium', long: 'Long' }
export const HUMORS: Record<CoachText['humor'], string> = { none: 'None', light: 'Light', dry: 'Dry' }
export const FOCUSES: Record<Focus, string> = {
  openings: 'Openings',
  middlegames: 'Middlegames',
  endgames: 'Endgames',
  tactics: 'Tactics',
  calculation: 'Calculation',
  defense: 'Defense',
  checkmates: 'Checkmates',
  time_management: 'Clock',
}
export const MAX_FOCUSES = 3

/** What the browser remembers. There are no accounts, so it also knows which created coaches belong to the user. */
export interface CoachMemory {
  /** The coach for new reviews and for the study plan. */
  current: string
  /** Ids of the coaches that the user has created. */
  own: string[]
  /** The coach of every review, by game. */
  byGame: Record<string, string>
}

const KEY = 'chess-coach.coaches'
const NOTHING: CoachMemory = { current: DEFAULT_COACH.id, own: [], byGame: {} }

export function loadMemory(): CoachMemory {
  try {
    return { ...NOTHING, ...JSON.parse(localStorage.getItem(KEY) ?? '{}') }
  } catch {
    return NOTHING
  }
}

export function saveMemory(memory: CoachMemory): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(memory))
  } catch {
    // Private windows may refuse. The choice then lasts until the page is closed.
  }
}
