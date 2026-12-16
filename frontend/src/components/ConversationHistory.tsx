// Saved conversations for one repository (spec 003, US2). Mounted only while the History panel is open.

import { Fragment, useEffect, useState } from "react";

import { apiRequest } from "../api/client";
import type { ConversationDetail, ConversationSummary } from "../api/types";
import { formatIST } from "../time";
import { messageOf } from "./errors";
import { TrashIcon } from "./icons";

interface Props {
  repoId: string;
  activeId: string | null;
  onOpen: (conversation: ConversationDetail) => void;
  onDeleted: (id: string) => void;
}

export function ConversationHistory({ repoId, activeId, onOpen, onDeleted }: Props) {
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  // The conversation the user is being asked to confirm deleting, if any.
  const [asking, setAsking] = useState<ConversationSummary | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiRequest<ConversationSummary[]>("GET", `/repos/${repoId}/conversations`)
      .then((rows) => {
        if (!cancelled) setItems(rows);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(messageOf(err));
      });
    return () => {
      cancelled = true;
    };
  }, [repoId]);

  async function open(id: string) {
    setPending(true);
    setError(null);
    try {
      onOpen(await apiRequest<ConversationDetail>("GET", `/conversations/${id}`));
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setPending(false);
    }
  }

  async function remove(item: ConversationSummary) {
    setAsking(null);
    setPending(true);
    setError(null);
    try {
      await apiRequest<void>("DELETE", `/conversations/${item.id}`);
      setItems((current) => (current ?? []).filter((row) => row.id !== item.id));
      onDeleted(item.id);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-label="Saved conversations">
      {error ? (
        <p role="alert" className="alert-error mb-2">
          {error}
        </p>
      ) : null}
      {items === null ? (
        <p className="text-sm text-ink-3">Loading…</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-ink-3">No saved conversations yet. Ask a question to start one.</p>
      ) : (
        <ul className="space-y-1.5">
          {items.map((item) => {
            const active = item.id === activeId;
            return (
              <Fragment key={item.id}>
              <li className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void open(item.id)}
                  disabled={pending}
                  aria-current={active ? "true" : undefined}
                  className={`min-w-0 flex-1 rounded-lg border px-3 py-2 text-left transition ${
                    active ? "border-accent bg-surface" : "border-line bg-surface hover:border-line-strong"
                  }`}
                >
                  <span className="block truncate text-sm font-medium text-ink">{item.title}</span>
                  <span className="block text-xs text-ink-3">
                    {item.turn_count === 1 ? "1 question" : `${item.turn_count} questions`} · {formatIST(item.updated_at)}
                  </span>
                </button>
                <button
                  type="button"
                  aria-label={`Delete conversation: ${item.title}`}
                  title="Delete conversation"
                  onClick={() => setAsking(item)}
                  disabled={pending}
                  className="btn-ghost p-2"
                >
                  <TrashIcon />
                </button>
              </li>
              {asking?.id === item.id ? (
                <li>
                  <div role="dialog" aria-label="Confirm deletion" className="panel space-y-3 p-4 text-sm text-ink-2">
                    <p>
                      Delete &ldquo;{item.title}&rdquo; and all of its saved answers? This removes the saved
                      conversation only. The repository is not changed.
                    </p>
                    <div className="flex gap-2">
                      <button type="button" onClick={() => void remove(item)} disabled={pending} className="btn-danger">
                        Confirm delete
                      </button>
                      <button type="button" onClick={() => setAsking(null)} className="btn-ghost px-3 py-1.5 text-xs">
                        Cancel
                      </button>
                    </div>
                  </div>
                </li>
              ) : null}
              </Fragment>
            );
          })}
        </ul>
      )}
    </section>
  );
}
