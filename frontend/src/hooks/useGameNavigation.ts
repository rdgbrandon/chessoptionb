import { useCallback, useEffect, useState } from 'react'

function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
  )
}

export interface GameNavigation {
  ply: number
  goTo: (ply: number) => void
  first: () => void
  previous: () => void
  next: () => void
  last: () => void
}

/**
 * Tracks which position of a game is shown. Left/Right step one half-move,
 * Up/Down jump to the start and the end. Keys are ignored while the user types.
 */
export function useGameNavigation(totalPlies: number): GameNavigation {
  const [ply, setPly] = useState(0)

  const goTo = useCallback(
    (target: number) => setPly(Math.min(Math.max(target, 0), totalPlies)),
    [totalPlies],
  )
  const first = useCallback(() => setPly(0), [])
  const last = useCallback(() => setPly(totalPlies), [totalPlies])
  const previous = useCallback(() => setPly((current) => Math.max(current - 1, 0)), [])
  const next = useCallback(() => setPly((current) => Math.min(current + 1, totalPlies)), [totalPlies])

  useEffect(() => {
    const actions: Record<string, () => void> = {
      ArrowLeft: previous,
      ArrowRight: next,
      ArrowUp: first,
      ArrowDown: last,
    }
    function onKeyDown(event: KeyboardEvent) {
      const action = actions[event.key]
      if (!action || event.ctrlKey || event.metaKey || event.altKey || isTyping(event.target)) return
      event.preventDefault()
      action()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [first, previous, next, last])

  return { ply, goTo, first, previous, next, last }
}
