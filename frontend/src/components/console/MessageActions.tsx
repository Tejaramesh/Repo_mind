import { useEffect, useRef, useState } from "react";

interface Props {
  /** The text the Copy button copies. */
  text: string;
  /** Re-runs the same command. Shown on assistant answers. */
  onRetry?: () => void;
  /** Puts the message back in the composer for editing. Shown on user messages. */
  onEdit?: () => void;
}

/**
 * Message actions. Hidden until the message is hovered or any action has keyboard focus,
 * so the buttons are always reachable with a keyboard. Thumbs up and down are not offered
 * because the backend has no feedback endpoint.
 */
export function MessageActions({ text, onRetry, onEdit }: Props) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  const button =
    "inline-flex h-7 items-center gap-1.5 rounded-lg px-2 text-xs text-ink-3 transition hover:bg-muted hover:text-ink active:scale-95";

  return (
    <div className="flex items-center gap-0.5 opacity-40 transition-opacity focus-within:opacity-100 group-hover:opacity-100">
      <button type="button" onClick={copy} aria-label="Copy message" className={button}>
        {copied ? "Copied" : "Copy"}
      </button>
      {onEdit ? (
        <button type="button" onClick={onEdit} aria-label="Edit message" className={button}>
          Edit
        </button>
      ) : null}
      {onRetry ? (
        <button type="button" onClick={onRetry} aria-label="Retry this question" className={button}>
          Retry
        </button>
      ) : null}
    </div>
  );
}
