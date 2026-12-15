import { useState } from "react";

import { applyTheme, currentTheme, type Theme } from "../theme";

interface Props {
  /** Shown on signed-in pages. Omitted on the sign-in page. */
  onSignOut?: () => void;
  /** "contained" lines the header up with the centred page column; "fluid" spans the full width. */
  width?: "contained" | "fluid";
}

function SunIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4 fill-current">
      <path d="M10 2.5a.75.75 0 0 1 .75.75v1.5a.75.75 0 0 1-1.5 0v-1.5A.75.75 0 0 1 10 2.5Zm0 11.25a3.75 3.75 0 1 0 0-7.5 3.75 3.75 0 0 0 0 7.5Zm7.5-3.75a.75.75 0 0 1-.75.75h-1.5a.75.75 0 0 1 0-1.5h1.5a.75.75 0 0 1 .75.75ZM5.25 10a.75.75 0 0 1-.75.75h-1.5a.75.75 0 0 1 0-1.5h1.5A.75.75 0 0 1 5.25 10Zm8.28-3.53a.75.75 0 0 1 0 1.06l-1.06 1.06a.75.75 0 1 1-1.06-1.06l1.06-1.06a.75.75 0 0 1 1.06 0ZM7.59 12.66a.75.75 0 0 1 0 1.06l-1.06 1.06a.75.75 0 1 1-1.06-1.06l1.06-1.06a.75.75 0 0 1 1.06 0Zm7.59 2.12a.75.75 0 0 1-1.06 0l-1.06-1.06a.75.75 0 1 1 1.06-1.06l1.06 1.06a.75.75 0 0 1 0 1.06ZM7.59 7.34a.75.75 0 0 1-1.06 0L5.47 6.28a.75.75 0 0 1 1.06-1.06l1.06 1.06a.75.75 0 0 1 0 1.06ZM10 16.25a.75.75 0 0 1 .75.75v1.5a.75.75 0 0 1-1.5 0v-1.5a.75.75 0 0 1 .75-.75Z" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" className="h-4 w-4 fill-current">
      <path d="M17.3 12.4a7.5 7.5 0 0 1-9.7-9.7.75.75 0 0 0-1-.95 8.5 8.5 0 1 0 11.6 11.6.75.75 0 0 0-.9-.95Z" />
    </svg>
  );
}

/** Top bar shared by every page: the logo on the left, theme switch and account actions on the right. */
export function AppHeader({ onSignOut, width = "contained" }: Props) {
  const [theme, setTheme] = useState<Theme>(() => currentTheme());
  const next: Theme = theme === "dark" ? "light" : "dark";

  function toggleTheme() {
    applyTheme(next);
    setTheme(next);
  }

  const inner = width === "contained" ? "mx-auto max-w-5xl" : "";
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface/80 backdrop-blur supports-[backdrop-filter]:bg-surface/70">
      <div className={`flex h-16 items-center justify-between gap-4 px-6 ${inner}`}>
        <a
          href="#/"
          className="flex items-center gap-2.5 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
        >
          <img src="/logo.svg" alt="" width={32} height={32} className="h-8 w-8" />
          <span className="text-[15px] font-semibold tracking-tight text-ink">
            Repo<span className="text-accent-text">Mind</span>
          </span>
        </a>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${next} theme`}
            title={`Switch to ${next} theme`}
            className="grid h-9 w-9 place-items-center rounded-lg border border-line-strong bg-surface text-ink-2 shadow-sm transition hover:bg-subtle hover:text-ink"
          >
            {theme === "dark" ? <SunIcon /> : <MoonIcon />}
          </button>
          {onSignOut ? (
            <button type="button" className="btn-ghost" onClick={onSignOut}>
              Sign out
            </button>
          ) : null}
        </div>
      </div>
    </header>
  );
}
