import { type ReactNode, useEffect, useRef, useState } from "react";

/**
 * A fenced code block with a header showing its language and a working Copy button.
 * Syntax colours come from highlight.js via rehype-highlight; this component only adds the chrome.
 */
export function CodeBlock({ language, children }: { language?: string; children: ReactNode }) {
  const preRef = useRef<HTMLPreElement>(null);
  const [copied, setCopied] = useState(false);

  // Clear the "Copied" state after a moment, and cancel the timer if the block unmounts.
  useEffect(() => {
    if (!copied) {
      return;
    }
    const timer = window.setTimeout(() => setCopied(false), 1600);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copy() {
    const text = preRef.current?.textContent ?? "";
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      // Clipboard access can be refused by the browser; the text stays selectable instead.
      setCopied(false);
    }
  }

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-white/10 bg-slate-950/80">
      <div className="flex items-center justify-between border-b border-white/10 px-3.5 py-1.5">
        <span className="font-mono text-xs text-slate-400">{language ?? "text"}</span>
        <button
          type="button"
          onClick={copy}
          aria-label={copied ? "Code copied to clipboard" : "Copy code"}
          className="rounded-md px-2 py-0.5 text-xs text-slate-300 transition hover:bg-white/10 hover:text-white"
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre ref={preRef} className="overflow-x-auto p-4 text-[13px] leading-relaxed">
        {children}
      </pre>
    </div>
  );
}
