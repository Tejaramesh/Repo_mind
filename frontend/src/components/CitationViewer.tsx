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
        className="inline-flex items-center gap-1.5 rounded-md bg-indigo-400/10 px-2 py-1 font-mono text-xs text-indigo-200 ring-1 ring-inset ring-indigo-400/25 transition hover:bg-indigo-400/20"
      >
        {where}
      </button>
      {open ? (
        <div className="mt-2 space-y-2 rounded-xl border border-white/10 bg-slate-950/70 p-3.5">
          <p className="font-mono text-xs text-slate-400">{where}</p>
          <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-slate-200">
            {citation.excerpt}
          </pre>
        </div>
      ) : null}
    </div>
  );
}
