import type { ReactNode } from 'react'
import type { PieceRenderObject } from 'react-chessboard'

/**
 * An original flat piece set. Each piece is a few overlapping shapes: the
 * shapes are stroked first and then filled again without a stroke, which
 * leaves one clean outline around the whole silhouette.
 */
interface Palette {
  fill: string
  shade: string
  outline: string
}

const WHITE: Palette = { fill: '#f9f9f8', shade: '#d6d5d3', outline: '#4f4d4a' }
const BLACK: Palette = { fill: '#5a5855', shade: '#4a4846', outline: '#262523' }

const BASE = <path d="M22 90v-5q0-8 9-8h38q9 0 9 8v5z" />

interface Shape {
  silhouette: ReactNode
  /** Shadow on the right-hand side, drawn over the fill. */
  shadow?: ReactNode
  /** Lines and eyes, drawn in the outline color. */
  details?: ReactNode
}

const SHAPES: Record<string, Shape> = {
  P: {
    silhouette: (
      <>
        <circle cx="50" cy="35" r="14" />
        <rect x="33" y="46" width="34" height="9" rx="4.5" />
        <path d="M42 53h16c0 12 13 16 16 28H26c3-12 16-16 16-28z" />
      </>
    ),
    shadow: <path d="M55 22a14 14 0 0 1 0 26c7-7 7-19 0-26zM52 55h6c0 12 13 16 15 22H61c-2-8-9-12-9-22z" />,
  },
  R: {
    silhouette: (
      <>
        <path d="M27 16h11v7h7v-7h10v7h7v-7h11v19q0 6-6 6H33q-6 0-6-6z" />
        <path d="M35 38h30l4 42H31z" />
      </>
    ),
    shadow: <path d="M64 23v-7h9v19q0 6-6 6h-8q5-4 5-10zM56 42h9l3 35H58z" />,
    details: <path d="M34 42h32" />,
  },
  B: {
    silhouette: (
      <>
        <circle cx="50" cy="13" r="5.5" />
        <path d="M50 16c13 8 20 20 18 32-1 7-5 12-9 15H41c-4-3-8-8-9-15-2-12 5-24 18-32z" />
        <rect x="35" y="61" width="30" height="8" rx="4" />
        <path d="M42 66h16l3 14H39z" />
      </>
    ),
    shadow: <path d="M61 25c6 7 8 15 7 23-1 7-5 12-9 13h-6c8-8 11-22 8-36z" />,
    details: <path d="M58 27 50 46" strokeWidth="5" />,
  },
  N: {
    silhouette: (
      <path d="M34 80c-3-15 10-21 13-30-5 3-10 3-13 7-3 5-10 6-14 1-3-5-1-9 3-14 5-7 6-14 12-19l1-12 10 8c20 1 34 18 32 44l-3 15z" />
    ),
    shadow: <path d="M52 22c17 4 28 20 26 43l-3 12H61c9-19 6-40-9-55z" />,
    details: (
      <>
        <circle cx="39" cy="34" r="2.6" fill="currentColor" stroke="none" />
        <path d="M47 50c3-2 5-5 6-9" />
      </>
    ),
  },
  Q: {
    silhouette: (
      <>
        <circle cx="15" cy="31" r="5" />
        <circle cx="33" cy="19" r="5" />
        <circle cx="50" cy="14" r="5" />
        <circle cx="67" cy="19" r="5" />
        <circle cx="85" cy="31" r="5" />
        <path d="M16 34l14 30h40l14-30-18 14 1-26-13 23-4-28-4 28-13-23 1 26z" />
        <path d="M30 61h40l-4 19H34z" />
      </>
    ),
    shadow: <path d="M84 34 70 64l-4 13H56l7-20 3-9z" />,
    details: <path d="M31 64h38" />,
  },
  K: {
    silhouette: (
      <>
        <path d="M46 7h8v7h7v7h-7v10h-8V21h-7v-7h7z" />
        <path d="M50 28c7 0 10 4 12 9 12-8 27-1 25 13-2 11-11 15-17 23H30c-6-8-15-12-17-23-2-14 13-21 25-13 2-5 5-9 12-9z" />
        <path d="M30 70h40v10H30z" />
      </>
    ),
    shadow: <path d="M78 35c7 2 10 8 9 15-2 11-11 15-17 23v4H60c1-12 20-20 18-42z" />,
    details: <path d="M50 71c0-14 5-24 14-25 10-1 13 10 2 19M50 71c0-14-5-24-14-25-10-1-13 10-2 19M30 72h40" />,
  },
}

function renderPiece(shape: Shape, palette: Palette) {
  const body = (
    <>
      {shape.silhouette}
      {BASE}
    </>
  )
  return (
    <svg viewBox="0 0 100 100" width="100%" height="100%" strokeLinejoin="round" strokeLinecap="round">
      <g fill={palette.outline} stroke={palette.outline} strokeWidth="6">
        {body}
      </g>
      <g fill={palette.fill}>{body}</g>
      <g fill={palette.shade}>{shape.shadow}</g>
      <g fill="none" color={palette.outline} stroke="currentColor" strokeWidth="3">
        <path d="M25 77.5h50" />
        {shape.details}
      </g>
    </svg>
  )
}

export const pieces: PieceRenderObject = Object.fromEntries(
  Object.entries(SHAPES).flatMap(([type, shape]) => [
    [`w${type}`, () => renderPiece(shape, WHITE)],
    [`b${type}`, () => renderPiece(shape, BLACK)],
  ]),
)
