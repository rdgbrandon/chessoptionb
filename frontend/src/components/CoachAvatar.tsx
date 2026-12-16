import type { Avatar } from '../api'

interface CoachAvatarProps {
  avatar: Avatar
  /** Names the portrait. Leave it out where the name stands beside it. */
  name?: string
  className?: string
}

const INK = '#2b2a27'
const GOLD = '#e0a13a'
const CREAM = '#f3ead6'

const FACES: Record<Avatar['face'], string> = {
  oval: 'M19 28c0-9 6-13 13-13s13 4 13 13c0 10-6 18-13 18s-13-8-13-18z',
  round: 'M18 30c0-10 6-15 14-15s14 5 14 15c0 9-6 15.5-14 15.5s-14-6.5-14-15.5z',
  square: 'M19 27c0-8 5-12 13-12s13 4 13 12v9c0 5-5 9.5-8 10h-10c-3-.5-8-5-8-10z',
}

/** Hair that lies behind the head. */
function HairBehind({ style, color }: { style: Avatar['hair_style']; color: string }) {
  switch (style) {
    case 'bald':
      return null
    case 'bun':
      return (
        <>
          <circle cx="32" cy="9" r="7" fill={color} />
          <path d="M14 30c0-13 8-20 18-20s18 7 18 20c0 6-2 11-4 14H18c-2-3-4-8-4-14z" fill={color} />
        </>
      )
    case 'ponytail':
      return (
        <>
          <path d="M44 14c10-4 15 5 12 14-2 7-1 12 2 16-8 0-12-6-11-14 0-6-1-10-5-12z" fill={color} />
          <path d="M16 28c0-12 7-18 16-18s16 6 16 18v4H16z" fill={color} />
        </>
      )
    case 'long':
      return <path d="M12 32c0-15 9-23 20-23s20 8 20 23c0 8 1 14 3 20H9c2-6 3-12 3-20z" fill={color} />
    case 'curly':
      return (
        <g fill={color}>
          {[[17, 29, 6], [16, 21, 6.5], [21, 14, 7], [32, 11.5, 7.5], [43, 14, 7], [48, 21, 6.5], [47, 29, 6]].map(([x, y, r]) => (
            <circle key={x} cx={x} cy={y} r={r} />
          ))}
        </g>
      )
    case 'spiky':
      return (
        <path
          d="M16 31l-4-7 5-1-4-8 7 2-1-9 7 5 4-8 4 7 6-6 1 8 8-4-3 8 6 1-5 5v7z"
          fill={color}
          strokeLinejoin="round"
        />
      )
    case 'short':
      return <path d="M16 31c-1-13 6-20 16-20s17 7 16 20z" fill={color} />
  }
}

/** Hair that falls onto the forehead. */
function HairInFront({ style, color }: { style: Avatar['hair_style']; color: string }) {
  switch (style) {
    case 'bald':
      return null
    case 'spiky':
      return <path d="M18 27c0-8 5-13 14-13s14 5 14 13l-4-5-3 3-4-5-4 5-4-5-3 5-3-3z" fill={color} />
    case 'short':
      return <path d="M17.5 28c0-9 5-14 14.5-14s14.5 5 14.5 14c-2-2-3-4-3.5-7-8 1.5-15 .5-20-1-2 2-4 5-5.5 8z" fill={color} />
    case 'curly':
      return (
        <g fill={color}>
          <circle cx="22" cy="19" r="4.5" />
          <circle cx="29" cy="17" r="4.5" />
          <circle cx="36" cy="17" r="4.5" />
          <circle cx="42" cy="19.5" r="4.5" />
        </g>
      )
    default:
      return <path d="M18 29c0-10 6-15 14-15s14 5 14 15c-3-3-5-6-6-9-5 3-13 4-17 3-2 1-4 3-5 6z" fill={color} />
  }
}

function Beard({ color }: { color: string }) {
  return (
    <path
      d="M18.8 32c2 3 3 5 6 4.5 2-1.5 4-2 7.2-2s5.2.5 7.2 2c3 .5 4-1.5 6-4.5 0 10-5 17-13.2 17s-13.2-7-13.2-17z"
      fill={color}
    />
  )
}

/** What is worn around the neck lies over the outfit, everything else over the face. */
function Accessory({ kind, color, hair }: { kind: Avatar['accessory']; color: string; hair: string }) {
  switch (kind) {
    case 'none':
      return null
    case 'scarf':
      return <path d="M25 48c3 5 11 5 14 0l2 3c-4 6-14 6-18 0z" fill={color} />
    case 'bow_tie':
      return (
        <g fill={color}>
          <path d="M32 54l-8-4.5v9zM32 54l8-4.5v9z" strokeLinejoin="round" />
          <circle cx="32" cy="54" r="2.2" fill={shade(color, 0.75)} />
        </g>
      )
    case 'tie':
      return <path d="M29.5 50h5l-1 4 2.5 10h-8l2.5-10z" fill={color} />
    case 'cap':
      return (
        <>
          <path d="M16.5 21c1-10 8-14 15.5-14s14.5 4 15.5 14c-9-2.5-22-2.5-31 0z" fill={color} />
          <path d="M16 22c9-4 23-4 32 0 2 1.5 2 3.5 1 3.5-10-3-24-3-34 0-1 0-1-2 1-3.5z" fill={shade(color, 0.75)} />
        </>
      )
    case 'top_hat':
      return (
        <>
          <path d="M21 1h22l-2 18H23z" fill={INK} />
          <path d="M22.6 14h18.8l-.6 5H23.2z" fill={color} />
          <rect x="13" y="18" width="38" height="4" rx="2" fill={INK} />
        </>
      )
    case 'headband':
      return <path d="M18 25c1-2 1.5-4 3-5.5 7-2 15-2 22 0 1.5 1.5 2 3.5 3 5.5-8-2.5-20-2.5-28 0z" fill={color} />
    case 'earrings':
      return (
        <g fill={color}>
          <circle cx="18" cy="37.5" r="2" />
          <circle cx="46" cy="37.5" r="2" />
        </g>
      )
    case 'eyepatch':
      return (
        <>
          <path d="M18 23l28 9" stroke={INK} strokeWidth="1.6" />
          <path d="M33.5 28h9c.5 5-2 8-4.5 8s-5-3-4.5-8z" fill={hair === INK ? '#1b1a18' : INK} />
        </>
      )
  }
}

/** Portrait of a coach, drawn from a few parameters. */
export default function CoachAvatar({ avatar, name, className = 'size-10' }: CoachAvatarProps) {
  const { skin, hair_color: hair, outfit_color: outfit, hair_style, accessory } = avatar
  const shadow = shade(skin, 0.85)
  // What is worn should stand out from the outfit.
  const color = distance(outfit, GOLD) < 110 ? CREAM : GOLD
  const isWorn = accessory === 'scarf' || accessory === 'bow_tie' || accessory === 'tie'
  const worn = <Accessory kind={accessory} color={color} hair={hair} />
  return (
    <svg
      viewBox="0 0 64 64"
      className={`shrink-0 rounded ${className}`}
      {...(name ? { role: 'img', 'aria-label': name } : { 'aria-hidden': true })}
    >
      <rect width="64" height="64" fill="#dfe7e4" />
      <HairBehind style={hair_style} color={hair} />
      <path d="M26 42h12v10H26z" fill={shadow} />
      <path d="M8 64c1-10 9-14 18-15 2 3 10 3 12 0 9 1 17 5 18 15z" fill={outfit} />
      {isWorn && worn}
      <circle cx="18.5" cy="32" r="3" fill={shadow} />
      <circle cx="45.5" cy="32" r="3" fill={shadow} />
      <path d={FACES[avatar.face]} fill={skin} />
      {avatar.beard && <Beard color={hair} />}
      <HairInFront style={hair_style} color={hair} />
      <path
        d="M22.5 26.5q3.5-2 6 0M35.5 26.5q2.5-2 6 0"
        fill="none"
        stroke={hair_style === 'bald' && !avatar.beard ? shade(skin, 0.55) : shade(hair, 0.85)}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <circle cx="26" cy="31.5" r="1.7" fill={INK} />
      <circle cx="38" cy="31.5" r="1.7" fill={INK} />
      {avatar.glasses && (
        <g fill="none" stroke={distance(skin, INK) < 110 ? CREAM : INK} strokeWidth="1.4">
          <circle cx="26" cy="31.5" r="5" />
          <circle cx="38" cy="31.5" r="5" />
          <path d="M31 31q1-1 2 0" />
        </g>
      )}
      <path d="M32 34v2.5" stroke={shadow} strokeWidth="1.6" strokeLinecap="round" />
      <path d="M27.5 39.5q4.5 3.5 9 0" fill="none" stroke={avatar.beard ? shade(skin, 0.95) : '#8d4b3a'} strokeWidth="1.7" strokeLinecap="round" />
      {!isWorn && worn}
    </svg>
  )
}

const channels = (color: string) => [1, 3, 5].map((start) => parseInt(color.slice(start, start + 2), 16))

/** A darker version of the color: 1 leaves it as it is, 0 is black. */
function shade(color: string, factor: number): string {
  return `#${channels(color)
    .map((value) => Math.round(value * factor).toString(16).padStart(2, '0'))
    .join('')}`
}

function distance(one: string, other: string): number {
  const values = channels(other)
  return Math.hypot(...channels(one).map((value, index) => value - values[index]!))
}
