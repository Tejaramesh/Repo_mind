import { type FormEvent, useRef, useState } from "react";

import { apiRequest } from "../api/client";
import type { AskResponse, ImpactResponse } from "../api/types";
import { HELP_TEXT, parseCommand } from "../commands/parse";
import { formatIST } from "../time";
import { CitationViewer } from "./CitationViewer";
import { messageOf } from "./errors";

type Entry =
  | { id: number; at: string; kind: "user"; text: string }
  | { id: number; at: string; kind: "info"; text: string }
  | { id: number; at: string; kind: "error"; text: string }
  | { id: number; at: string; kind: "ask"; response: AskResponse }
  | { id: number; at: string; kind: "impact"; response: ImpactResponse };

type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;

interface Props {
  repoId: string;
  ready: boolean;
}

const EXAMPLES = ["/ask what does this project do?", "/impact src/index.ts", "/help"];

export function CommandConsole({ repoId, ready }: Props) {
  const [input, setInput] = useState("");
  const [entries, setEntries] = useState<Entry[]>([
    {
      id: 0,
      at: new Date().toISOString(),
      kind: "info",
      text: "Type /ask <question> or /impact <file path>. Type /help for the list.",
    },
  ]);
  const [busy, setBusy] = useState(false);
  const nextId = useRef(1);

  function push(entry: DistributiveOmit<Entry, "id" | "at">) {
    const id = nextId.current++;
    const at = new Date().toISOString();
    setEntries((current) => [...current, { ...entry, id, at } as Entry]);
  }

  async function run(raw: string) {
    const parsed = parseCommand(raw);
    push({ kind: "user", text: raw.trim() || "(empty)" });

    if (parsed.kind === "help") {
      push({ kind: "info", text: HELP_TEXT });
      return;
    }
    if (parsed.kind === "error") {
      push({ kind: "error", text: parsed.message });
      return;
    }
    if (!ready) {
      push({
        kind: "error",
        text: "This repository is not ready yet. Wait until indexing finishes, then try again.",
      });
      return;
    }
    if (busy) {
      push({ kind: "error", text: "One command is already running. Wait for it to finish." });
      return;
    }

    setBusy(true);
    try {
      if (parsed.kind === "ask") {
        const response = await apiRequest<AskResponse>("POST", "/ask", {
          repo_id: repoId,
          question: parsed.question,
        });
        push({ kind: "ask", response });
      } else {
        const response = await apiRequest<ImpactResponse>("POST", "/impact", {
          repo_id: repoId,
          file_path: parsed.filePath,
        });
        push({ kind: "impact", response });
      }
    } catch (err) {
      push({ kind: "error", text: messageOf(err) });
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const raw = input;
    setInput("");
    void run(raw);
  }

  return (
    <section className="card flex h-[70vh] min-h-[480px] flex-col overflow-hidden md:h-[calc(100vh-4rem)]">
      <div className="flex items-center justify-between border-b border-white/10 bg-white/[0.02] px-5 py-3.5">
        <div className="flex items-center gap-2.5">
          <span className="flex gap-1.5" aria-hidden="true">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-400/70" />
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400/70" />
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
          </span>
          <span className="text-sm font-medium text-slate-200">Console</span>
        </div>
        <span className={`badge ${ready ? "badge-ready" : "badge-indexing"}`}>
          {ready ? "Ready" : "Not ready"}
        </span>
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5" aria-live="polite">
        {entries.map((entry) => (
          <Row key={entry.id} entry={entry} onRetryImpact={(filePath) => void run(`/impact ${filePath}`)} />
        ))}
        {busy ? (
          <p className="flex items-center gap-2 text-sm text-slate-400">
            <span className="h-2 w-2 animate-pulse rounded-full bg-indigo-400" aria-hidden="true" />
            Working…
          </p>
        ) : null}
      </div>

      <div className="space-y-3 border-t border-white/10 bg-slate-950/40 p-4">
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => setInput(example.split(" ")[0] + " ")}
              className="rounded-full border border-white/10 bg-white/5 px-3 py-1 font-mono text-xs text-slate-300 transition hover:border-indigo-400/40 hover:text-white"
            >
              {example.split(" ")[0]}
            </button>
          ))}
        </div>
        <form onSubmit={onSubmit} className="flex gap-2" aria-label="Command">
          <input
            type="text"
            aria-label="Command input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={!ready}
            placeholder={ready ? "/ask your question or /impact file/path" : "Indexing…"}
            className="input flex-1 font-mono disabled:opacity-50"
          />
          <button type="submit" disabled={!ready || busy} className="btn-primary">
            Run
          </button>
        </form>
      </div>
    </section>
  );
}

function explanationMessage(reason: ImpactResponse["explanation_unavailable_reason"]): string {
  if (reason === "model_unavailable") {
    return "The AI model is busy right now, so no explanation was written. The dependents above are complete.";
  }
  return "The explanation could not be generated. The dependents above are complete.";
}

function Row({ entry, onRetryImpact }: { entry: Entry; onRetryImpact: (filePath: string) => void }) {
  return (
    <div className="space-y-1.5">
      <time dateTime={entry.at} className="block font-mono text-[11px] text-slate-500">
        {formatIST(entry.at)}
      </time>
      <RowBody entry={entry} onRetryImpact={onRetryImpact} />
    </div>
  );
}

function RowBody({ entry, onRetryImpact }: { entry: Entry; onRetryImpact: (filePath: string) => void }) {
  switch (entry.kind) {
    case "user":
      return (
        <p className="font-mono text-sm text-indigo-300">
          <span className="select-none text-slate-500">&gt; </span>
          {entry.text}
        </p>
      );
    case "info":
      return <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-400">{entry.text}</pre>;
    case "error":
      return (
        <p role="alert" className="alert-error">
          {entry.text}
        </p>
      );
    case "ask":
      return (
        <article className="panel space-y-4 p-5">
          <div className="flex items-center justify-between">
            <h3 className="eyebrow text-slate-400">Answer</h3>
            <span
              className={`badge ${
                entry.response.confidence === "high"
                  ? "badge-ready"
                  : entry.response.confidence === "low"
                    ? "badge-indexing"
                    : "badge-idle"
              }`}
            >
              {entry.response.confidence === "high" || entry.response.confidence === "low"
                ? `${entry.response.confidence} confidence`
                : "no matching code"}
            </span>
          </div>
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">{entry.response.answer}</p>
          {entry.response.citations.length > 0 ? (
            <div className="space-y-2 border-t border-white/10 pt-4">
              <h4 className="eyebrow text-slate-400">Sources</h4>
              {entry.response.citations.map((c, i) => (
                <CitationViewer key={`${c.file_path}:${c.start_line}:${i}`} citation={c} />
              ))}
            </div>
          ) : null}
        </article>
      );
    case "impact":
      return (
        <article className="panel space-y-4 p-5">
          <h3 className="eyebrow text-slate-400">Impact</h3>
          <p className="text-xs italic text-slate-400">{entry.response.scope_note}</p>
          {entry.response.dependency_info === "not_available" ? (
            <p className="text-sm text-slate-200">{entry.response.message}</p>
          ) : entry.response.dependents && entry.response.dependents.length > 0 ? (
            <ul className="space-y-2 text-sm">
              {entry.response.dependents.map((d) => (
                <li key={d.file_path} className="flex items-center gap-2.5">
                  <span className="font-mono text-slate-200">{d.file_path}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-300">No files depend on this file.</p>
          )}
          {entry.response.dependency_info === "available" ? (
            entry.response.explanation_available && entry.response.explanation ? (
              <p className="whitespace-pre-wrap border-t border-white/10 pt-4 text-sm leading-relaxed text-slate-200">
                {entry.response.explanation}
              </p>
            ) : (
              <div className="space-y-3 border-t border-white/10 pt-4">
                <p className="text-sm text-amber-200">
                  {explanationMessage(entry.response.explanation_unavailable_reason)}
                </p>
                <button
                  type="button"
                  onClick={() => onRetryImpact(entry.response.file_path)}
                  className="btn-ghost px-3 py-1.5 text-xs"
                >
                  Retry explanation
                </button>
              </div>
            )
          ) : null}
        </article>
      );
  }
}
