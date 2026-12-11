import { type FormEvent, useState } from "react";

import { apiRequest } from "../api/client";
import type { IngestResponse } from "../api/types";
import { messageOf } from "./errors";

interface Props {
  onQueued: (result: IngestResponse) => void;
}

export function RepoUrlForm({ onQueued }: Props) {
  const [url, setUrl] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!confirmed || busy) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      // authorization_confirmed is sent only as true, and only after the checkbox is ticked.
      const result = await apiRequest<IngestResponse>("POST", "/ingest", {
        url: url.trim(),
        authorization_confirmed: true,
      });
      onQueued(result);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-5" aria-label="Index a repository">
      <label className="block space-y-2">
        <span className="block text-sm font-medium text-slate-200">Public GitHub repository URL</span>
        <input
          type="url"
          required
          placeholder="https://github.com/owner/name"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          className="input font-mono"
        />
      </label>
      <label className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/[0.03] p-3.5 text-sm text-slate-400">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
          className="mt-0.5 h-4 w-4 accent-indigo-500"
        />
        <span>
          I confirm I am authorized to index this repository. Indexed data is kept until I delete
          it.
        </span>
      </label>
      <button type="submit" disabled={!confirmed || busy} className="btn-primary">
        Index repository
      </button>
      {error ? (
        <p role="alert" className="alert-error">
          {error}
        </p>
      ) : null}
    </form>
  );
}
