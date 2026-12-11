import { useEffect, useRef, useState } from "react";

import { apiRequest } from "../api/client";
import type { JobResponse } from "../api/types";
import { embedDetail, failureMessage, stageLabel, stageProgress } from "../indexing";
import { messageOf } from "./errors";

const POLL_MS = 2000;

interface Props {
  jobId: string;
  onFinished?: (job: JobResponse) => void;
}

export function JobStatus({ jobId, onFinished }: Props) {
  const [job, setJob] = useState<JobResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const finishedRef = useRef(onFinished);
  finishedRef.current = onFinished;

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function poll() {
      try {
        const next = await apiRequest<JobResponse>("GET", `/jobs/${jobId}`);
        if (cancelled) {
          return;
        }
        setJob(next);
        if (next.status === "done" || next.status === "failed") {
          finishedRef.current?.(next);
          return;
        }
        timer = window.setTimeout(poll, POLL_MS);
      } catch (err) {
        if (!cancelled) {
          setError(messageOf(err));
        }
      }
    }

    poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [jobId]);

  if (error) {
    return (
      <p role="alert" className="alert-error">
        {error}
      </p>
    );
  }
  if (!job) {
    return <p className="text-sm text-slate-400">Checking indexing status…</p>;
  }
  const tone =
    job.status === "done"
      ? "border-emerald-400/25 bg-emerald-500/10 text-emerald-200"
      : job.status === "failed"
        ? "border-rose-400/25 bg-rose-500/10 text-rose-200"
        : "border-amber-400/25 bg-amber-400/10 text-amber-200";
  if (job.status === "failed") {
    return (
      <div role="alert" className={`rounded-xl border px-3.5 py-2.5 text-sm ${tone}`}>
        <p className="font-medium">Indexing failed</p>
        <p className="mt-1 text-xs">{failureMessage(job.failure_reason)}</p>
      </div>
    );
  }
  if (job.status === "done") {
    return (
      <div className={`rounded-xl border px-3.5 py-2.5 text-sm ${tone}`} aria-live="polite">
        <span className="font-medium">Indexing complete. The repository is ready.</span>
      </div>
    );
  }
  return (
    <div className={`rounded-xl border px-3.5 py-2.5 text-sm ${tone}`} aria-live="polite">
      <span className="font-medium">{stageLabel(job.stage, job.status)}</span>
      {job.status === "running" ? (
        <span className="ml-2 text-xs text-amber-200">
          Step {stageProgress(job.stage).done} of {stageProgress(job.stage).total}
        </span>
      ) : null}
      {embedDetail(job.stage, job.embed_done, job.embed_total) ? (
        <p className="mt-1 text-xs text-amber-200">
          {embedDetail(job.stage, job.embed_done, job.embed_total)}
        </p>
      ) : null}
    </div>
  );
}
