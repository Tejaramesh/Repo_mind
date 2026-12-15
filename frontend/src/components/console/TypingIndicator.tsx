/** Shown while a request is running. Announced once to screen readers, then animated visually only. */
export function TypingIndicator() {
  return (
    <div role="status" aria-label="RepoMind is working on your request" className="flex items-center gap-3 py-2 text-sm text-ink-3">
      <span className="flex items-center gap-1" aria-hidden="true">
        <span className="h-2 w-2 motion-safe:animate-bounce rounded-full bg-accent [animation-delay:-0.3s]" />
        <span className="h-2 w-2 motion-safe:animate-bounce rounded-full bg-accent [animation-delay:-0.15s]" />
        <span className="h-2 w-2 motion-safe:animate-bounce rounded-full bg-accent" />
      </span>
      <span>Working…</span>
    </div>
  );
}
