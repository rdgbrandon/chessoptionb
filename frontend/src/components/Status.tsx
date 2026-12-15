export function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="flex items-center justify-center gap-3 p-10 text-ink-muted">
      <span className="size-5 animate-spin rounded-full border-2 border-ink-faint border-t-transparent" aria-hidden="true" />
      {label}
    </p>
  )
}

export function Failure({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-4 p-10 text-center">
      <p>{message}</p>
      <button
        type="button"
        onClick={onRetry}
        className="cursor-pointer rounded-md bg-raised px-4 py-2 font-semibold hover:bg-raised-hover"
      >
        Try again
      </button>
    </div>
  )
}
