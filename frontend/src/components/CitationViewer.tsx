import { useState } from "react";

import type { Citation } from "../api/types";

interface Props {
  citation: Citation;
}

/** A citation that opens to show its file, line range, and excerpt. Excerpts render as text only. */
export function CitationViewer({ citation }: Props) {
  const [open, setOpen] = useState(false);
  const where = `${citation.file_path}:${citation.start_line}-${citation.end_line}`;
  return (
    <div className="text-sm">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="inline-flex items-center gap-1.5 rounded-md bg-accent-soft px-2 py-1 font-mono text-xs text-accent-text ring-1 ring-inset ring-accent/20 transition hover:bg-accent-soft"
      >
        {where}
      </button>
      {open ? (
        <div className="mt-2 space-y-2 rounded-xl border border-line bg-subtle p-3.5">
          <p className="font-mono text-xs text-ink-3">{where}</p>
          <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-ink-2">
            {citation.excerpt}
          </pre>
        </div>
      ) : null}
    </div>
  );
}
