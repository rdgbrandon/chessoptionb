/** Portrait of the coach: an original character, drawn as SVG. */
export default function CoachAvatar({ className = 'size-10' }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" role="img" aria-label="Your coach" className={`shrink-0 rounded ${className}`}>
      <rect width="64" height="64" fill="#dfe7e4" />
      {/* Hair behind the head, then neck and sweater */}
      <circle cx="32" cy="9" r="7" fill="#4a3326" />
      <path d="M14 30c0-13 8-20 18-20s18 7 18 20c0 6-2 11-4 14H18c-2-3-4-8-4-14z" fill="#4a3326" />
      <path d="M26 42h12v10H26z" fill="#b97f59" />
      <path d="M8 64c1-10 9-14 18-15 2 3 10 3 12 0 9 1 17 5 18 15z" fill="#2f6f73" />
      <path d="M25 48c3 5 11 5 14 0l2 3c-4 6-14 6-18 0z" fill="#e0a13a" />
      {/* Face */}
      <circle cx="18.5" cy="32" r="3" fill="#c98f67" />
      <circle cx="45.5" cy="32" r="3" fill="#c98f67" />
      <path d="M19 28c0-9 6-13 13-13s13 4 13 13c0 10-6 18-13 18s-13-8-13-18z" fill="#d9a27e" />
      <path d="M18 29c0-10 6-15 14-15s14 5 14 15c-3-3-5-6-6-9-5 3-13 4-17 3-2 1-4 3-5 6z" fill="#4a3326" />
      <path d="M22.5 26.500q3.5-2 6 0M35.5 26.500q2.5-2 6 0" fill="none" stroke="#4a3326" strokeWidth="1.5" strokeLinecap="round" />
      <circle cx="26" cy="31.5" r="1.7" fill="#2b2a27" />
      <circle cx="38" cy="31.5" r="1.7" fill="#2b2a27" />
      <g fill="none" stroke="#2b2a27" strokeWidth="1.4">
        <circle cx="26" cy="31.5" r="5" />
        <circle cx="38" cy="31.5" r="5" />
        <path d="M31 31q1-1 2 0" />
      </g>
      <path d="M32 34v2.5" stroke="#b97f59" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M27.5 39.500q4.5 3.5 9 0" fill="none" stroke="#8d4b3a" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  )
}
