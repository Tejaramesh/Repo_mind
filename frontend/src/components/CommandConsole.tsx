import { type FormEvent, useEffect, useRef, useState } from "react";

import { apiRequest } from "../api/client";
import type { AskResponse, ConversationDetail, ImpactResponse } from "../api/types";
import { HELP_TEXT, parseCommand } from "../commands/parse";
import { formatIST } from "../time";
import { CitationViewer } from "./CitationViewer";
import { Composer } from "./console/Composer";
import { Markdown } from "./console/Markdown";
import { MessageActions } from "./console/MessageActions";
import { Suggestions } from "./console/Suggestions";
import { TypingIndicator } from "./console/TypingIndicator";
import { ConversationHistory } from "./ConversationHistory";
import { type Entry, entriesFromTurns } from "./conversationEntries";
import { messageOf } from "./errors";

type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;

interface Props {
  repoId: string;
  ready: boolean;
}

/** Within this many pixels of the bottom, new messages keep the view pinned to the latest. */
const BOTTOM_THRESHOLD_PX = 80;

export function CommandConsole({ repoId, ready }: Props) {
  const [input, setInput] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [busy, setBusy] = useState(false);
  const [atBottom, setAtBottom] = useState(true);
  // The saved conversation that new questions are added to. Null means the next question starts one.
  const [activeId, setActiveId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  // Changing this remounts the history list, so it reloads after a new answer is saved.
  const [historyKey, setHistoryKey] = useState(0);
  const nextId = useRef(1);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);

  // Keep the newest message in view, unless the user has scrolled up to read earlier ones.
  useEffect(() => {
    const el = scrollerRef.current;
    if (el && atBottom) {
      el.scrollTop = el.scrollHeight;
    }
    // atBottom is intentionally left out: it only changes from user scrolling, not from new messages.
  }, [entries.length, busy]);

  function push(entry: DistributiveOmit<Entry, "id" | "at">) {
    const id = nextId.current++;
    const at = new Date().toISOString();
    setEntries((current) => [...current, { ...entry, id, at } as Entry]);
  }

  function fill(text: string) {
    setInput(text);
    composerRef.current?.focus();
  }

  function jumpToLatest() {
    const el = scrollerRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
    setAtBottom(true);
  }

  function onScroll() {
    const el = scrollerRef.current;
    if (el) {
      setAtBottom(el.scrollHeight - el.scrollTop - el.clientHeight < BOTTOM_THRESHOLD_PX);
    }
  }

  /** Shows a saved conversation's turns and makes it the one new questions are added to. */
  function openConversation(conversation: ConversationDetail) {
    if (busy) {
      push({ kind: "error", text: "Wait for the current question to finish before opening another conversation." });
      return;
    }
    const restored = entriesFromTurns(conversation.turns, conversation.id, nextId.current);
    nextId.current = restored.nextId;
    setEntries(restored.entries);
    setActiveId(conversation.id);
    setAtBottom(true);
    setHistoryOpen(false);
  }

  function startNewConversation() {
    setEntries([]);
    setActiveId(null);
    setAtBottom(true);
  }

  function conversationDeleted(id: string) {
    if (id === activeId) {
      startNewConversation();
    }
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
          ...(activeId !== null ? { conversation_id: activeId } : {}),
        });
        push({ kind: "ask", command: `/ask ${parsed.question}`, response });
        // The server saved this turn: the answer belongs to this conversation, and the history list is stale.
        setActiveId(response.conversation_id);
        setHistoryKey((key) => key + 1);
      } else {
        const response = await apiRequest<ImpactResponse>("POST", "/impact", {
          repo_id: repoId,
          file_path: parsed.filePath,
        });
        push({ kind: "impact", command: `/impact ${parsed.filePath}`, response });
      }
    } catch (err) {
      push({ kind: "error", text: messageOf(err) });
    } finally {
      setBusy(false);
    }
  }

  function onSubmit() {
    const raw = input;
    // Blank input is not a command: nothing is posted to the thread and no error is shown.
    if (raw.trim() === "") return;
    setInput("");
    void run(raw);
  }

  const hasUserMessage = entries.some((entry) => entry.kind === "user");

  return (
    <section className="card flex h-[70vh] min-h-[480px] flex-col overflow-hidden md:h-[calc(100vh-4rem)]">
      <div className="flex items-center justify-between gap-3 border-b border-line bg-subtle px-5 py-3.5">
        <span className="text-sm font-semibold text-ink-2">Conversation</span>
        <div className="flex items-center gap-2">
          <button type="button" onClick={startNewConversation} disabled={busy} className="btn-ghost px-3 py-1.5 text-xs">
            New conversation
          </button>
          <button
            type="button"
            onClick={() => setHistoryOpen((open) => !open)}
            aria-expanded={historyOpen}
            className="btn-ghost px-3 py-1.5 text-xs"
          >
            History
          </button>
          <span className={`badge ${ready ? "badge-ready" : "badge-indexing"}`}>{ready ? "Ready" : "Not ready"}</span>
        </div>
      </div>

      {historyOpen ? (
        <ConversationHistory
          key={historyKey}
          repoId={repoId}
          activeId={activeId}
          onOpen={openConversation}
          onDeleted={conversationDeleted}
        />
      ) : null}

      <div className="relative min-h-0 flex-1">
        <div ref={scrollerRef} onScroll={onScroll} className="h-full overflow-y-auto px-4 py-6 sm:px-6">
          <div role="log" aria-live="polite" aria-label="Conversation" className="mx-auto flex max-w-3xl flex-col gap-6">
            {hasUserMessage ? null : (
              <div className="space-y-4">
                <p className="text-sm text-ink-3">
                  Ask about this repository, or check which files depend on one. Pick a starter or type a command.
                </p>
                <Suggestions onPick={fill} disabled={!ready} />
              </div>
            )}
            {entries.map((entry) => (
              <Message key={entry.id} entry={entry} onEdit={fill} onRun={(command) => void run(command)} />
            ))}
            {busy ? <TypingIndicator /> : null}
          </div>
        </div>
        {atBottom ? null : (
          <button
            type="button"
            onClick={jumpToLatest}
            className="absolute bottom-3 left-1/2 -translate-x-1/2 rounded-full border border-line-strong bg-surface px-3.5 py-1.5 text-xs font-medium text-ink-2 shadow-md transition hover:text-ink"
          >
            Jump to latest
          </button>
        )}
      </div>

      <div className="border-t border-line bg-subtle p-3 sm:p-4">
        <div className="mx-auto max-w-3xl">
          <Composer
            ref={composerRef}
            value={input}
            onChange={setInput}
            onSubmit={onSubmit}
            disabled={!ready}
            busy={busy}
            placeholder={ready ? "Ask a question, or type /impact <file path>" : "Indexing…"}
            onCommand={fill}
          />
        </div>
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

function Timestamp({ at }: { at: string }) {
  return (
    <time dateTime={at} className="font-mono text-[11px] text-ink-4">
      {formatIST(at)}
    </time>
  );
}

/** The assistant's avatar: the RepoMind mark, shown beside each answer. */
function Avatar() {
  return <img src="/logo.svg" alt="" width={28} height={28} className="mt-0.5 h-7 w-7 shrink-0 rounded-lg" />;
}

/** Assistant output sits in a soft bubble beside the avatar, as in the chat reference design. */
function AssistantBubble({ children }: { children: React.ReactNode }) {
  return <div className="min-w-0 flex-1 space-y-3 rounded-2xl rounded-tl-md border border-line bg-surface px-4 py-3.5 shadow-sm">{children}</div>;
}

function Message({
  entry,
  onEdit,
  onRun,
}: {
  entry: Entry;
  onEdit: (text: string) => void;
  onRun: (command: string) => void;
}) {
  switch (entry.kind) {
    case "user":
      return (
        <div className="group flex flex-col items-end gap-1">
          <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-accent px-4 py-2.5 font-mono text-sm text-on-accent shadow-sm">
            {entry.text}
          </div>
          <div className="flex items-center gap-2">
            <MessageActions text={entry.text} onEdit={() => onEdit(entry.text)} />
            <Timestamp at={entry.at} />
          </div>
        </div>
      );

    case "info":
      return (
        <div className="group flex gap-3">
          <Avatar />
          <AssistantBubble>
            <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-ink-2">{entry.text}</pre>
          </AssistantBubble>
        </div>
      );

    case "error":
      return (
        <div className="space-y-1">
          <p role="alert" className="alert-error">
            {entry.text}
          </p>
          <Timestamp at={entry.at} />
        </div>
      );

    case "ask":
      return (
        <div className="group flex gap-3">
          <Avatar />
          <div className="min-w-0 flex-1 space-y-2">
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
            <AssistantBubble>
              <Markdown text={entry.response.answer} />
              {entry.response.citations.length > 0 ? (
                <div className="space-y-2 border-t border-line pt-3">
                  <h4 className="eyebrow text-ink-3">Sources</h4>
                  {entry.response.citations.map((c, i) => (
                    <CitationViewer key={`${c.file_path}:${c.start_line}:${i}`} citation={c} />
                  ))}
                </div>
              ) : null}
            </AssistantBubble>
            <div className="flex items-center gap-2 pl-1">
              <MessageActions text={entry.response.answer} onRetry={() => onRun(entry.command)} />
              <Timestamp at={entry.at} />
            </div>
          </div>
        </div>
      );

    case "impact":
      return (
        <div className="group flex gap-3">
          <Avatar />
          <div className="min-w-0 flex-1 space-y-2">
            <span className="eyebrow block text-ink-3">Impact</span>
            <AssistantBubble>
              <p className="text-xs italic text-ink-3">{entry.response.scope_note}</p>
              {entry.response.dependency_info === "not_available" ? (
                <p className="text-sm text-ink-2">{entry.response.message}</p>
              ) : entry.response.dependents && entry.response.dependents.length > 0 ? (
                <ul className="space-y-2 rounded-xl border border-line bg-subtle p-3 text-sm">
                  {entry.response.dependents.map((d) => (
                    <li key={d.file_path} className="flex items-center gap-2.5">
                      <span className="font-mono text-ink">{d.file_path}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-ink-2">No files depend on this file.</p>
              )}
              {entry.response.dependency_info === "available" ? (
                entry.response.explanation_available && entry.response.explanation ? (
                  <Markdown text={entry.response.explanation} />
                ) : (
                  <div className="space-y-3 border-t border-line pt-3">
                    <p className="text-sm text-warning">
                      {explanationMessage(entry.response.explanation_unavailable_reason)}
                    </p>
                    <button type="button" onClick={() => onRun(entry.command)} className="btn-ghost px-3 py-1.5 text-xs">
                      Retry explanation
                    </button>
                  </div>
                )
              ) : null}
            </AssistantBubble>
            <div className="flex items-center gap-2 pl-1">
              <MessageActions text={entry.response.explanation ?? entry.response.scope_note} />
              <Timestamp at={entry.at} />
            </div>
          </div>
        </div>
      );
  }
}
