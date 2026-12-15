import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

export default function UsernameForm() {
  const [username, setUsername] = useState('')
  const navigate = useNavigate()
  const trimmed = username.trim()

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (trimmed) navigate(`/players/${encodeURIComponent(trimmed)}`)
  }

  return (
    <form onSubmit={onSubmit} className="flex w-full gap-2">
      <input
        value={username}
        onChange={(event) => setUsername(event.target.value)}
        aria-label="Chess.com username"
        placeholder="Chess.com username"
        autoComplete="off"
        autoCapitalize="none"
        spellCheck={false}
        className="min-w-0 flex-1 rounded-md border border-white/10 bg-page px-4 py-3 outline-none placeholder:text-ink-faint focus:border-accent"
      />
      <button
        type="submit"
        disabled={!trimmed}
        className="cursor-pointer rounded-md bg-accent px-5 py-3 font-bold text-white hover:bg-accent-hover disabled:cursor-default disabled:opacity-50"
      >
        Show games
      </button>
    </form>
  )
}
