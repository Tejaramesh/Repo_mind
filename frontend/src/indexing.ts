// Indexing progress and failure text, shared by the repository list, the job status line, and the
// repository page. The stage order matches the pipeline in backend/app/ingestion/pipeline.py.

export const INDEX_STAGES = [
  { key: "clone", label: "Cloning repository from GitHub" },
  { key: "discover", label: "Finding source files" },
  { key: "scan", label: "Checking files for secrets" },
  { key: "links", label: "Mapping imports" },
  { key: "chunk", label: "Splitting code into chunks" },
  { key: "embed", label: "Creating embeddings" },
  { key: "publish", label: "Saving the index" },
] as const;

const FAILURE_MESSAGES: Record<string, string> = {
  clone_failed:
    "RepoMind could not download this repository from GitHub. Check that the URL is correct and the repository is public, then index it again.",
  embedding_failed:
    "Creating embeddings failed. This is usually the Gemini free-tier quota or a temporary API error. Wait a while, then index it again.",
  no_indexable_files:
    "No readable text files were found in this repository, so there is nothing to index.",
  repo_too_large: "This repository is too large to index on the free tier.",
  repo_too_many_files: "This repository has too many files to index.",
  repo_deleted: "The repository was deleted while it was being indexed.",
  interrupted:
    "Indexing was interrupted because the worker stopped. Index it again to retry.",
  internal_error:
    "Something went wrong while indexing. Index it again. If it fails repeatedly, check the worker log.",
};

/** Plain-language text for a failed job's reason code. Unknown codes get a generic message. */
export function failureMessage(reason: string | null | undefined): string {
  if (!reason) {
    return "Indexing failed. Index it again to retry.";
  }
  return FAILURE_MESSAGES[reason] ?? `Indexing failed (${reason}). Index it again to retry.`;
}

/** Human label for a pipeline stage, or the generic queued/running wording when unknown. */
export function stageLabel(stage: string | null | undefined, status: string | null | undefined): string {
  const found = INDEX_STAGES.find((s) => s.key === stage);
  if (found) {
    return found.label;
  }
  return status === "queued" ? "Waiting for a worker" : "Starting";
}

/** Progress through the pipeline: completed stages out of total, 0 when the stage is unknown. */
export function stageProgress(stage: string | null | undefined): { done: number; total: number } {
  const total = INDEX_STAGES.length;
  const index = INDEX_STAGES.findIndex((s) => s.key === stage);
  return { done: index === -1 ? 0 : index + 1, total };
}

/**
 * Embedding progress as text, e.g. "120 of 480 chunks (25%)". Null outside the embed stage or when
 * the chunk total is not known yet (no total, or zero chunks).
 */
export function embedDetail(
  stage: string | null | undefined,
  done: number | null | undefined,
  total: number | null | undefined,
): string | null {
  if (stage !== "embed" || done == null || total == null || total <= 0) {
    return null;
  }
  const percent = Math.min(100, Math.round((done / total) * 100));
  return `${done} of ${total} chunks (${percent}%)`;
}

export function isActive(status: string | null | undefined): boolean {
  return status === "queued" || status === "running";
}
