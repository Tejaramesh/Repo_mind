import { useEffect, useRef, useState } from "react";

import { apiRequest } from "../api/client";
import type { ConversationDetail, RepoRow } from "../api/types";
import { embedDetail, failureMessage, isActive, stageLabel, stageProgress } from "../indexing";
import { type ConsoleRequest, CommandConsole } from "./CommandConsole";
import { ConversationHistory } from "./ConversationHistory";
import { CloseIcon, MenuIcon, PlusIcon } from "./icons";
import { formatIST } from "../time";
import { messageOf } from "./errors";

interface Props {
  repoId: string;
}

function statusOf(repo: RepoRow): { label: string; tone: string } {
  if (repo.has_complete_index) {
    return { label: "Ready", tone: "badge-ready" };
  }
  if (repo.index_status === "failed") {
    return { label: "Failed", tone: "badge-failed" };
  }
  return { label: "Indexing", tone: "badge-indexing" };
}

/** Repository workspace: a collapsible menu on the left (history, details, guide) and the command console on the right. */
export function RepoPage({ repoId }: Props) {
  const [repo, setRepo] = useState<RepoRow | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  // Bumping this remounts the history list so it reloads after a save.
  const [historyKey, setHistoryKey] = useState(0);
  const [request, setRequest] = useState<ConsoleRequest | null>(null);
  const nonce = useRef(0);
  const [sidebarWidth, setSidebarWidth] = useState(320);

  const MIN_SIDEBAR = 220;
  const MAX_SIDEBAR = 480;
  const clampWidth = (w: number) => Math.min(MAX_SIDEBAR, Math.max(MIN_SIDEBAR, w));

  /** Drag the sidebar's right edge to resize it. */
  function startResize(event: React.PointerEvent) {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = sidebarWidth;
    function move(ev: PointerEvent) {
      setSidebarWidth(clampWidth(startWidth + ev.clientX - startX));
    }
    function up() {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  /** Keyboard resize on the separator: Left and Right arrows move it 16px. */
  function onResizeKey(event: React.KeyboardEvent) {
    if (event.key === "ArrowLeft") setSidebarWidth((w) => clampWidth(w - 16));
    if (event.key === "ArrowRight") setSidebarWidth((w) => clampWidth(w + 16));
  }

  function requestNew() {
    nonce.current += 1;
    setRequest({ kind: "new", nonce: nonce.current });
  }

  function requestOpen(conversation: ConversationDetail) {
    nonce.current += 1;
    setRequest({ kind: "open", conversation, nonce: nonce.current });
  }

  useEffect(() => {
    let cancelled = false;
    apiRequest<RepoRow[]>("GET", "/repos")
      .then((rows) => {
        if (!cancelled) {
          setRepo(rows.find((r) => r.repo_id === repoId) ?? null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(messageOf(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [repoId]);

  const menuToggle = sidebarOpen ? null : (
    <button
      type="button"
      onClick={() => setSidebarOpen(true)}
      aria-label="Open menu"
      aria-controls="repo-sidebar"
      title="Open menu"
      className="btn-ghost p-1.5"
    >
      <MenuIcon />
    </button>
  );

  const header = (
    <div className="panel flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1.5 px-4 py-2.5">
      <a
        href="#/"
        title="Back to all repositories"
        className="inline-flex items-center gap-1.5 text-sm text-ink-3 transition hover:text-ink"
      >
        <span aria-hidden="true">←</span> Back
      </a>
      {menuToggle}
      {error ? (
        <p role="alert" className="alert-error">
          {error}
        </p>
      ) : repo === undefined ? (
        <span className="text-sm text-ink-3">Loading repository…</span>
      ) : repo === null ? (
        <p role="alert" className="alert-error">
          This repository is not available to you.
        </p>
      ) : (
        <>
          <h1 className="min-w-0 truncate text-base font-semibold text-ink">
            {repo.github_owner}/{repo.github_name}
          </h1>
          <span className={`badge ${statusOf(repo).tone}`}>{statusOf(repo).label}</span>
          {isActive(repo.index_status) ? (
            <span className="text-xs text-warning">
              {stageLabel(repo.index_stage, repo.index_status)} ({stageProgress(repo.index_stage).done} of{" "}
              {stageProgress(repo.index_stage).total})
              {embedDetail(repo.index_stage, repo.index_embed_done, repo.index_embed_total)
                ? ` · ${embedDetail(repo.index_stage, repo.index_embed_done, repo.index_embed_total)}`
                : null}
            </span>
          ) : null}
          <span className="text-xs text-ink-3">
            {repo.file_count ?? "—"} files · commit{" "}
            <span className="font-mono text-ink-2">{repo.commit_sha ? repo.commit_sha.slice(0, 7) : "—"}</span> ·
            indexed {formatIST(repo.indexed_at)}
          </span>
          <a
            href={repo.source_url}
            target="_blank"
            rel="noreferrer"
            className="text-xs text-accent-text underline decoration-accent/40 underline-offset-2 hover:text-accent-text"
          >
            View on GitHub
          </a>
          {repo.index_status === "failed" ? (
            <p role="alert" className="alert-error w-full text-xs">
              {failureMessage(repo.failure_reason)}
            </p>
          ) : null}
        </>
      )}
    </div>
  );

  return (
    <div
      className="grid flex-1 grid-cols-1 md:grid-cols-1"
      style={sidebarOpen ? { gridTemplateColumns: `${sidebarWidth}px 1fr` } : undefined}
    >
      {sidebarOpen ? (
        <aside
          id="repo-sidebar"
          aria-label="Repository menu"
          className="relative space-y-5 border-b border-line bg-subtle p-5 md:sticky md:top-16 md:h-[calc(100vh-4rem)] md:overflow-y-auto md:border-b-0 md:border-r"
        >
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={requestNew}
              aria-label="New conversation"
              title="New conversation"
              className="btn-ghost inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
            >
              <PlusIcon />
              New conversation
            </button>
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close menu"
              aria-controls="repo-sidebar"
              title="Close menu"
              className="btn-ghost p-2"
            >
              <CloseIcon />
            </button>
          </div>

          <div
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize menu"
            aria-valuemin={MIN_SIDEBAR}
            aria-valuemax={MAX_SIDEBAR}
            aria-valuenow={sidebarWidth}
            tabIndex={0}
            onPointerDown={startResize}
            onKeyDown={onResizeKey}
            className="absolute inset-y-0 right-0 z-10 hidden w-1.5 cursor-col-resize transition hover:bg-accent/40 focus:bg-accent/40 focus:outline-none md:block"
          />

          {repo ? (
            <section className="space-y-2">
              <h2 className="eyebrow">History</h2>
              <ConversationHistory
                key={historyKey}
                repoId={repoId}
                activeId={activeId}
                onOpen={requestOpen}
                onDeleted={(id) => {
                  if (id === activeId) {
                    setActiveId(null);
                    requestNew();
                  }
                }}
              />
            </section>
          ) : null}
        </aside>
      ) : null}

      <main className="flex min-w-0 flex-col gap-3 p-4 md:h-[calc(100vh-4rem)] md:overflow-hidden md:p-6">
        {header}
        {repo ? (
          <CommandConsole
            repoId={repoId}
            ready={repo.has_complete_index}
            activeId={activeId}
            onActiveChange={setActiveId}
            onSaved={(id) => {
              setActiveId(id);
              setHistoryKey((k) => k + 1);
            }}
            request={request}
          />
        ) : null}
      </main>
    </div>
  );
}
