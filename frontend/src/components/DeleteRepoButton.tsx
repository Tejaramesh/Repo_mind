import { useState } from "react";

import { apiRequest } from "../api/client";
import { messageOf } from "./errors";

interface Props {
  repoId: string;
  label: string;
  onDeleted: (repoId: string) => void;
}

export function DeleteRepoButton({ repoId, label, onDeleted }: Props) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  async function confirm() {
    setBusy(true);
    try {
      await apiRequest("DELETE", `/repos/${repoId}`);
      setAsking(false);
      setResult("Indexed data deleted. The repository on GitHub was not changed.");
      onDeleted(repoId);
    } catch (err) {
      setAsking(false);
      setResult(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      {!asking ? (
        <button
          type="button"
          onClick={() => {
            setResult(null);
            setAsking(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-400/25 px-3 py-1.5 text-xs font-medium text-rose-300 transition hover:bg-rose-500/10"
        >
          Delete indexed data
        </button>
      ) : (
        <div role="dialog" aria-label="Confirm deletion" className="panel space-y-3 p-4 text-sm text-slate-300">
          <p>
            Delete the indexed data for {label}? This removes RepoMind&apos;s copy only. It does not
            change the repository on GitHub.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={confirm}
              disabled={busy}
              className="btn-danger"
            >
              Confirm delete
            </button>
            <button
              type="button"
              onClick={() => setAsking(false)}
              className="btn-ghost px-3 py-1.5 text-xs"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {result ? <p role="status" className="text-xs text-slate-400">{result}</p> : null}
    </div>
  );
}
