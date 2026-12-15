export interface Suggestion {
  title: string;
  hint: string;
  /** The text placed in the composer. The user reviews it and presses Run. */
  command: string;
}

const SUGGESTIONS: Suggestion[] = [
  { title: "What does this project do?", hint: "A question about the whole repository", command: "/ask what does this project do?" },
  { title: "Where does the program start?", hint: "A question about how the code is organised", command: "/ask where does the program start?" },
  { title: "What depends on a file?", hint: "Impact of changing one file", command: "/impact " },
];

/** Starter cards for an empty conversation. Picking one fills the composer. */
export function Suggestions({ onPick, disabled }: { onPick: (command: string) => void; disabled: boolean }) {
  return (
    <div className="grid gap-3 sm:grid-cols-3" role="list" aria-label="Suggested questions">
      {SUGGESTIONS.map((s) => (
        <div role="listitem" key={s.title}>
          <button
            type="button"
            onClick={() => onPick(s.command)}
            disabled={disabled}
            className="flex h-full w-full flex-col items-start gap-1 rounded-xl border border-line bg-subtle p-3.5 text-left transition hover:border-accent/40 hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span className="text-sm font-medium text-ink">{s.title}</span>
            <span className="text-xs text-ink-3">{s.hint}</span>
          </button>
        </div>
      ))}
    </div>
  );
}
