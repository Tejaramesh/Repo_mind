import { type FormEvent, useEffect, useRef, useState } from "react";

import { apiRequest, streamPost } from "../api/client";
import type { AskResponse, Citation, ConversationDetail, ImpactResponse } from "../api/types";
import { HELP_TEXT, parseCommand } from "../commands/parse";
import { formatIST } from "../time";
import { displayText } from "./citationText";
import { CitationViewer } from "./CitationViewer";
import { CommandGuide } from "./CommandGuide";
import { Composer } from "./console/Composer";
import { Markdown } from "./console/Markdown";
import { MessageActions } from "./console/MessageActions";
import { Suggestions } from "./console/Suggestions";
import { TypingIndicator } from "./console/TypingIndicator";
import { type Entry, entriesFromTurns } from "./conversationEntries";
import { messageOf } from "./errors";

type DistributiveOmit<T, K extends PropertyKey> = T extends unknown ? Omit<T, K> : never;
type StreamingEntry = Extract<Entry, { kind: "streaming" }>;

/** Adds sources not already listed, keyed by file and line range. */
function mergeSources(current: Citation[], incoming: Citation[]): Citation[] {
  const seen = new Set(current.map((c) => `${c.file_path}:${c.start_line}:${c.end_line}`));
  const added = incoming.filter((c) => {
    const key = `${c.file_path}:${c.start_line}:${c.end_line}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return [...current, ...added];
}

/** Shown in place of the raw tool name while the model looks something up (spec 004). */
const STATUS_LABELS: Record<string, string> = {
  search_code: "Searching the code",
  read_file: "Reading a file",
  get_repo_overview: "Reading the repository overview",
  list_dependents: "Checking which files depend on it",
};

/** A request from the sidebar: open a saved conversation, or start a new one. The nonce makes each request unique. */
export type ConsoleRequest =
  | { kind: "open"; conversation: ConversationDetail; nonce: number }
  | { kind: "new"; nonce: number };

interface Props {
  repoId: string;
  ready: boolean;
  /** The saved conversation new questions are added to. Null means the next question starts one. */
  activeId: string | null;
  onActiveChange: (id: string | null) => void;
  /** Called after a question is saved, with the conversation it was saved to. */
  onSaved: (id: string) => void;
  request: ConsoleRequest | null;
}

/** Within this many pixels of the bottom, new messages keep the view pinned to the latest. */
const BOTTOM_THRESHOLD_PX = 80;

export function CommandConsole({ repoId, ready, activeId, onActiveChange, onSaved, request }: Props) {
  const [input, setInput] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [busy, setBusy] = useState(false);
  const [atBottom, setAtBottom] = useState(true);
  const nextId = useRef(1);
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);

  // Follow the newest message while a request is running, or when the user has just sent a question.
  // Once the answer is finished, stop following so the reader can start from the top of it.
  useEffect(() => {
    const el = scrollerRef.current;
    const last = entries[entries.length - 1];
    const streaming = entries.some((entry) => entry.kind === "streaming");
    // `busy` is not used here: it is still true in the same render that finishes the answer.
    const following = streaming || last?.kind === "user";
    if (el && atBottom && following) {
      el.scrollTop = el.scrollHeight;
    }
    // atBottom is intentionally left out: it only changes from user scrolling, not from new messages.
  }, [entries, busy]);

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
    onActiveChange(conversation.id);
    setAtBottom(true);
  }

  function startNewConversation() {
    setEntries([]);
    onActiveChange(null);
    setAtBottom(true);
  }

  // The sidebar asks for a conversation to open, or for a new one. Each request is applied once.
  useEffect(() => {
    if (request === null) return;
    if (request.kind === "open") {
      openConversation(request.conversation);
    } else {
      startNewConversation();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only a new request should trigger this
  }, [request]);

  async function run(raw: string) {
    const parsed = parseCommand(raw);
    push({ kind: "user", text: raw.trim() || "(empty)" });

    if (parsed.kind === "help") {
      push({ kind: "info", text: HELP_TEXT });
      push({ kind: "guide" });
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
        await askStreaming(parsed.question);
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

  /**
   * Streams one question (spec 004). Sources appear first, status lines name each lookup, and text is
   * added as it arrives. `done` replaces the streamed text with the checked answer; `error` replaces it
   * with the reason. Nothing is shown as an answer unless the server finished it.
   */
  async function askStreaming(question: string) {
    const id = nextId.current++;
    const at = new Date().toISOString();
    const command = `/ask ${question}`;
    let finished = false;
    setEntries((prev) => [
      ...prev,
      { id, at, kind: "streaming", command, sources: [], status: null, text: "" },
    ]);

    function patch(change: (entry: StreamingEntry) => StreamingEntry) {
      setEntries((prev) =>
        prev.map((entry) => (entry.id === id && entry.kind === "streaming" ? change(entry) : entry)),
      );
    }
    function replace(entry: Entry) {
      finished = true;
      setEntries((prev) => prev.map((row) => (row.id === id ? entry : row)));
    }

    try {
      await streamPost(
        "/ask/stream",
        {
          repo_id: repoId,
          question,
          ...(activeId !== null ? { conversation_id: activeId } : {}),
        },
        (frame) => {
          switch (frame.type) {
            case "sources":
              // Sources arrive as the answer cites them. Add each passage once, in order.
              patch((entry) => ({ ...entry, sources: mergeSources(entry.sources, frame.sources as Citation[]) }));
              break;
            case "status":
              patch((entry) => ({ ...entry, status: String(frame.tool) }));
              break;
            case "text":
              patch((entry) => ({ ...entry, status: null, text: entry.text + String(frame.text) }));
              break;
            case "reset":
              // The streamed text and the sources it cited are discarded together.
              patch((entry) => ({ ...entry, status: null, text: "", sources: [] }));
              break;
            case "done": {
              const response: AskResponse = {
                answer: String(frame.answer),
                citations: frame.citations as Citation[],
                confidence: frame.confidence as AskResponse["confidence"],
                conversation_id: String(frame.conversation_id),
              };
              replace({ id, at, kind: "ask", command, response });
              // The server saved this turn: the answer belongs to this conversation, and the history list is stale.
              onSaved(response.conversation_id);
              break;
            }
            case "error":
              replace({ id, at, kind: "error", text: String(frame.message) });
              break;
          }
        },
      );
      if (!finished) {
        replace({ id, at, kind: "error", text: "The answer stopped before it finished. Try again." });
      }
    } catch (err) {
      replace({ id, at, kind: "error", text: messageOf(err) });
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
    <section className="card flex h-[70vh] min-h-[480px] flex-col overflow-hidden md:h-auto md:min-h-0 md:flex-1">
      <div className="relative min-h-0 flex-1">
        <div ref={scrollerRef} onScroll={onScroll} className="h-full overflow-y-auto px-4 py-4 sm:px-6">
          <div role="log" aria-live="polite" aria-label="Conversation" className="mx-auto flex max-w-3xl flex-col gap-6">
            {hasUserMessage ? null : (
              <Suggestions onPick={fill} disabled={!ready} />
            )}
            {entries.map((entry) => (
              <Message key={entry.id} entry={entry} onEdit={fill} onRun={(command) => void run(command)} />
            ))}
            {busy && !entries.some((entry) => entry.kind === "streaming") ? <TypingIndicator /> : null}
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

      <div className="border-t border-line bg-subtle px-3 py-2 sm:px-4">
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

/** Sources sit above the answer text, in the same place while streaming and after the answer is done (spec 004). */
function AnswerBody({
  sources,
  text,
  status,
  pending,
}: {
  sources: Citation[];
  text: string;
  status: string | null;
  pending: boolean;
}) {
  return (
    <AssistantBubble>
      {sources.length > 0 ? (
        <div className="space-y-2 border-b border-line pb-3">
          <h4 className="eyebrow text-ink-3">Sources</h4>
          {sources.map((c, i) => (
            <CitationViewer key={`${c.file_path}:${c.start_line}:${i}`} citation={c} />
          ))}
        </div>
      ) : null}
      {displayText(text) !== "" ? <Markdown text={displayText(text)} /> : null}
      {pending && status !== null ? (
        <p className="text-xs text-ink-3">{STATUS_LABELS[status] ?? "Looking things up"}…</p>
      ) : null}
      {pending && text === "" && status === null ? <TypingIndicator /> : null}
    </AssistantBubble>
  );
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

    case "guide":
      return (
        <div className="group flex gap-3">
          <Avatar />
          <AssistantBubble>
            <CommandGuide />
          </AssistantBubble>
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

    case "streaming":
      return (
        <div className="group flex gap-3">
          <Avatar />
          <div className="min-w-0 flex-1 space-y-2">
            {/* Same badge row as a finished answer, reserved so the layout does not move when it appears. */}
            <span aria-hidden="true" className="badge badge-idle invisible">
              no matching code
            </span>
            <AnswerBody sources={entry.sources} text={entry.text} status={entry.status} pending />
          </div>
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
            <AnswerBody sources={entry.response.citations} text={entry.response.answer} status={null} pending={false} />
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
