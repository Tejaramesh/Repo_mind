import { useEffect, useState } from "react";

import { apiRequest } from "../api/client";
import type { RepoRow } from "../api/types";
import { embedDetail, failureMessage, isActive, stageLabel, stageProgress } from "../indexing";
import { CommandConsole } from "./CommandConsole";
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

function GuideSection({
  title,
  example,
  children,
}: {
  title: string;
  example: string;
  children: React.ReactNode;
}) {
  return (
    <section className="panel space-y-2.5 p-4">
      <h3 className="font-mono text-sm text-accent-text">{title}</h3>
      <div className="space-y-2 text-sm leading-relaxed text-ink-2">{children}</div>
      <p className="font-mono text-xs text-ink-3">Example: {example}</p>
    </section>
  );
}

/** Which files /impact can analyse, and how strong the result is for each group. Mirrors the backend rules. */
function ImpactSupport() {
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="font-medium text-success">Tracked by imports (exact)</p>
        <p className="text-ink-3">
          .py, .js, .ts, .java, .html, .htm, .css. Dependents come from import or link statements.
        </p>
      </div>
      <div>
        <p className="font-medium text-warning">Tracked by name (approximate)</p>
        <p className="text-ink-3">
          Other text files, such as .md, .json, .yml, .yaml, .xml, .properties, .jsx, .tsx, .toml, .gradle,
          and Dockerfile. A file counts as a dependent when its text contains this file&apos;s exact name.
        </p>
      </div>
      <div>
        <p className="font-medium text-danger">Not available</p>
        <p className="text-ink-3">
          Images, media, documents, archives, compiled files, fonts, lockfiles, files over 500 KB, and files
          the secret scanner flagged. These are not indexed, so impact returns &quot;not in the index.&quot;
        </p>
      </div>
    </div>
  );
}

/** What each command does and what its output looks like. Shown beside the console. */
function CommandGuide() {
  return (
    <div className="space-y-3">
      <h2 className="eyebrow">How to use the commands</h2>

      <GuideSection title="/ask <question>" example="/ask how is the config loaded?">
        <p>
          Searches this repository&apos;s indexed code for the parts that match your question, then writes
          an answer from only those parts.
        </p>
        <p>
          <span className="text-ink">Output:</span> the answer with a high or low confidence badge,
          then a Sources list with each file and its line numbers.
        </p>
        <p>
          If the code does not contain an answer, the reply says there is not enough information in this
          repository.
        </p>
      </GuideSection>

      <GuideSection title="/impact <file path>" example="/impact src/index.ts">
        <p>
          Finds the files that import or reference the file you name, directly or through other files.
          Dependents include files that import it directly and files that import those files.
        </p>
        <p>
          <span className="text-ink">Output:</span> a scope note, the dependent files, and a short
          explanation. If nothing imports the file, the reply says no files depend on
          it.
        </p>
        <ImpactSupport />
        <p>
          Type the path from the repository root, exactly as it appears, including capital letters. Example:
          tests/test_login.py.
        </p>
      </GuideSection>

      <p className="text-xs text-ink-3">
        Questions are limited to 1,000 characters. Answers come only from this repository. Type /help in the
        console for the command list.
      </p>
    </div>
  );
}

/** Split-pane repository workspace: details and guide on the left, the command console on the right. */
export function RepoPage({ repoId }: Props) {
  const [repo, setRepo] = useState<RepoRow | null | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);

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

  return (
    <div className="grid flex-1 grid-cols-1 md:grid-cols-[380px_1fr]">
      <aside className="space-y-6 border-b border-line bg-subtle p-6  md:sticky md:top-16 md:h-[calc(100vh-4rem)] md:overflow-y-auto md:border-b-0 md:border-r">
        <a href="#/" className="inline-flex items-center gap-1.5 text-sm text-ink-3 transition hover:text-ink">
          <span aria-hidden="true">←</span> All repositories
        </a>

        {error ? (
          <p role="alert" className="alert-error">
            {error}
          </p>
        ) : repo === undefined ? (
          <p className="text-sm text-ink-3">Loading repository…</p>
        ) : repo === null ? (
          <p role="alert" className="alert-error">
            This repository is not available to you.
          </p>
        ) : (
          <>
            <div className="space-y-3">
              <h1 className="break-all text-xl font-semibold leading-tight text-ink">
                {repo.github_owner}/{repo.github_name}
              </h1>
              <a
                href={repo.source_url}
                target="_blank"
                rel="noreferrer"
                className="block break-all text-xs text-accent-text underline decoration-accent/40 underline-offset-2 hover:text-accent-text"
              >
                {repo.source_url}
              </a>
              <span className={`badge ${statusOf(repo).tone}`}>{statusOf(repo).label}</span>
              {isActive(repo.index_status) ? (
                <p className="text-xs text-warning">
                  {stageLabel(repo.index_stage, repo.index_status)} ({stageProgress(repo.index_stage).done} of{" "}
                  {stageProgress(repo.index_stage).total})
                  {embedDetail(repo.index_stage, repo.index_embed_done, repo.index_embed_total)
                    ? ` · ${embedDetail(repo.index_stage, repo.index_embed_done, repo.index_embed_total)}`
                    : null}
                </p>
              ) : null}
              {repo.index_status === "failed" ? (
                <p role="alert" className="alert-error text-xs">
                  {failureMessage(repo.failure_reason)}
                </p>
              ) : null}
            </div>

            <dl className="panel grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 p-4 text-sm">
              <dt className="text-ink-3">Files</dt>
              <dd className="text-ink">{repo.file_count ?? "—"}</dd>
              <dt className="text-ink-3">Commit</dt>
              <dd className="font-mono text-ink">{repo.commit_sha ? repo.commit_sha.slice(0, 7) : "—"}</dd>
              <dt className="text-ink-3">Indexed</dt>
              <dd className="text-ink">{formatIST(repo.indexed_at)}</dd>
            </dl>

            <CommandGuide />
          </>
        )}
      </aside>

      <main className="p-6 md:p-8">
        {repo ? (
          <CommandConsole repoId={repoId} ready={repo.has_complete_index} />
        ) : null}
      </main>
    </div>
  );
}
