import type { Weakness } from '../api'

/** What happened in an error, as the backend names it. */
export const WEAKNESSES: Record<Weakness, string> = {
  hanging_piece: 'Left a piece hanging',
  ignored_threat: 'Overlooked a piece in danger',
  missed_free_piece: 'Missed a free piece',
  allowed_fork: 'Allowed a fork',
  missed_fork: 'Missed a fork',
  allowed_pin: 'Let a piece be pinned',
  back_rank: 'Was hit on the back rank',
  allowed_mate: 'Allowed a forced checkmate',
  missed_mate: 'Missed a forced checkmate',
  lost_material: 'Lost material to another short tactic',
  missed_material: 'Missed another tactic that wins material',
}
