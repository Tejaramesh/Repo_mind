import { forwardRef, type KeyboardEvent, useImperativeHandle, useLayoutEffect, useRef } from "react";

import { MAX_QUESTION_CHARS } from "../../commands/parse";

/** Commands offered as chips under the input. Clicking one inserts it so the user can finish typing. */
const COMMANDS = ["/ask", "/impact", "/help"];
const MAX_TEXTAREA_PX = 200;

interface Props {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  /** Disables the input, chips, and Run (repository not ready). */
  disabled: boolean;
  /** Disables Run only, while a command is running. */
  busy: boolean;
  placeholder: string;
  onCommand: (command: string) => void;
}

/**
 * The command composer. A textarea that grows with its text (up to a cap), a live character count,
 * command chips, and a Run button. Enter sends; Shift+Enter inserts a line break.
 */
export const Composer = forwardRef<HTMLTextAreaElement, Props>(function Composer(
  { value, onChange, onSubmit, disabled, busy, placeholder, onCommand },
  ref,
) {
  const inner = useRef<HTMLTextAreaElement>(null);
  // Parents focus the textarea (for example after "Edit message"), so expose the element through the ref.
  useImperativeHandle(ref, () => inner.current as HTMLTextAreaElement);

  // Grow the textarea to fit its content, up to MAX_TEXTAREA_PX, then let it scroll.
  useLayoutEffect(() => {
    const el = inner.current;
    if (!el) {
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_TEXTAREA_PX)}px`;
  }, [value]);

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, except during IME composition or with Shift (a line break).
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  const overLimit = value.length > MAX_QUESTION_CHARS;

  return (
    <form
      aria-label="Command"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="rounded-2xl border border-line bg-subtle p-2.5 transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/20"
    >
      <textarea
        ref={inner}
        rows={1}
        aria-label="Command input"
        aria-describedby="command-count"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        disabled={disabled}
        placeholder={placeholder}
        className="block max-h-[200px] w-full resize-none bg-transparent px-2 py-1.5 font-mono text-sm text-ink placeholder:text-ink-4 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5">
        <div className="flex flex-wrap gap-1.5">
          {COMMANDS.map((command) => (
            <button
              key={command}
              type="button"
              disabled={disabled}
              onClick={() => onCommand(`${command} `)}
              className="rounded-full border border-line bg-subtle px-2.5 py-0.5 font-mono text-xs text-ink-2 transition hover:border-accent/40 hover:text-ink disabled:cursor-not-allowed disabled:opacity-50"
            >
              {command}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <span
            id="command-count"
            className={`font-mono text-[11px] tabular-nums ${overLimit ? "text-danger" : "text-ink-3"}`}
          >
            {value.length}/{MAX_QUESTION_CHARS}
          </span>
          <button type="submit" disabled={disabled || busy || value.trim() === ""} className="btn-primary px-3.5 py-1.5">
            Run
            <svg aria-hidden="true" viewBox="0 0 20 20" className="h-3.5 w-3.5 fill-current">
              <path d="M3.1 3.2a.75.75 0 0 1 .8-.1l12.5 6a.75.75 0 0 1 0 1.36l-12.5 6A.75.75 0 0 1 2.9 15.7L5.4 10 2.9 4.3a.75.75 0 0 1 .2-1.1Z" />
            </svg>
          </button>
        </div>
      </div>
    </form>
  );
});
