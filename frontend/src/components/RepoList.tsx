import { useCallback, useEffect, useState } from "react";

import { apiRequest } from "../api/client";
import type { RepoRow } from "../api/types";
import { DeleteRepoButton } from "./DeleteRepoButton";
import { embedDetail, failureMessage, isActive, stageLabel, stageProgress } from "../indexing";
import { messageOf } from "./errors";

const POLL_MS = 3000;

function badgeText(repo: RepoRow): string {
  if (isActive(repo.index_status)) {
    const { done, total } = stageProgress(repo.index_stage);
    return repo.index_stage ? `Indexing ${done}/${total}` : "Indexing";
  }
  if (repo.index_status === "failed") {
    return "Failed";
  }
  return repo.has_complete_index ? "Ready" : "Not ready";
}

function badgeTone(repo: RepoRow): string {
  if (isActive(repo.index_status)) {
    return "badge-indexing";
  }
  if (repo.index_status === "failed") {
    return "badge-failed";
  }
  return repo.has_complete_index ? "badge-ready" : "badge-idle";
}

function IndexProgress({
  stage,
  status,
  embedDone,
  embedTotal,
}: {
  stage: string | null;
  status: string | null;
  embedDone: number | null;
  embedTotal: number | null;
}) {
  const { done, total } = stageProgress(stage);
  const percent = stage ? Math.round((done / total) * 100) : 0;
  const detail = embedDetail(stage, embedDone, embedTotal);
  return (
    <div className="mt-4 space-y-2" aria-live="polite">
      <p className="text-xs text-amber-300">{stageLabel(stage, status)}</p>
      {detail ? <p className="text-xs text-amber-200">{detail}</p> : null}
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
        <div
          className="h-full rounded-full bg-gradient-to-r from-indigo-400 to-violet-400 transition-all duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>
      <p className="text-xs text-slate-500">
        Step {Math.max(done, 1)} of {total}
        {stage ? "" : " (waiting to start)"}
      </p>
    </div>
  );
}

interface Props {
  selectedId: string | null;
  refreshKey: number;
  onSelect: (repoId: string, label: string) => void;
  onDeleted: (repoId: string) => void;
}

export function RepoList({ selectedId, refreshKey, onSelect, onDeleted }: Props) {
  const [repos, setRepos] = useState<RepoRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRepos(await apiRequest<RepoRow[]>("GET", "/repos"));
      setError(null);
    } catch (err) {
      setError(messageOf(err));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  // Keep progress current: refresh every few seconds while any repository is queued or running.
  useEffect(() => {
    if (!repos?.some((r) => isActive(r.index_status))) {
      return;
    }
    const timer = window.setInterval(load, POLL_MS);
    return () => window.clearInterval(timer);
  }, [repos, load]);

  if (error) {
    return (
      <p role="alert" className="alert-error">
        {error}
      </p>
    );
  }
  if (repos === null) {
    return <p className="text-sm text-slate-400">Loading repositories…</p>;
  }
  if (repos.length === 0) {
    return (
      <div className="card p-8 text-center">
        <p className="text-sm text-slate-300">No repositories yet.</p>
        <p className="mt-1 text-sm text-slate-500">Add a public repository URL above to start.</p>
      </div>
    );
  }
  return (
    <ul className="grid gap-4 md:grid-cols-2">
      {repos.map((repo) => {
        const label = `${repo.github_owner}/${repo.github_name}`;
        const selected = selectedId === repo.repo_id;
        return (
          <li
            key={repo.repo_id}
            className={`card p-5 transition ${
              selected ? "ring-2 ring-indigo-400/60" : "hover:border-white/20 hover:bg-white/[0.06]"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <button
                type="button"
                onClick={() => onSelect(repo.repo_id, label)}
                aria-pressed={selected}
                disabled={!repo.has_complete_index}
                className="break-all text-left font-medium text-white transition hover:text-indigo-300 disabled:cursor-not-allowed disabled:text-slate-500"
              >
                {label}
                {selected ? " (selected)" : ""}
              </button>
              <span className={`badge shrink-0 ${badgeTone(repo)}`}>{badgeText(repo)}</span>
            </div>
            {isActive(repo.index_status) ? (
              <IndexProgress
                stage={repo.index_stage}
                status={repo.index_status}
                embedDone={repo.index_embed_done}
                embedTotal={repo.index_embed_total}
              />
            ) : null}
            {repo.index_status === "failed" ? (
              <p role="alert" className="alert-error mt-4 text-xs">
                {failureMessage(repo.failure_reason)}
              </p>
            ) : null}
            <div className="mt-4">
              <DeleteRepoButton
                repoId={repo.repo_id}
                label={label}
                onDeleted={(id) => {
                  onDeleted(id);
                  load();
                }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
