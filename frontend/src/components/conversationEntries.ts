// Maps a saved conversation (spec 003) to the entries the command console shows.

import type { AskResponse, Citation, ConversationTurn, ImpactResponse } from "../api/types";

/** Ask and impact entries keep the command text so Retry can run the same request again. */
export type Entry =
  | { id: number; at: string; kind: "user"; text: string }
  | { id: number; at: string; kind: "info"; text: string }
  | { id: number; at: string; kind: "error"; text: string }
  /** The command guide, shown after /help. */
  | { id: number; at: string; kind: "guide" }
  | { id: number; at: string; kind: "ask"; command: string; response: AskResponse }
  | { id: number; at: string; kind: "impact"; command: string; response: ImpactResponse }
  /** An answer being written (spec 004). Replaced by an ask or error entry when the stream ends. */
  | {
      id: number;
      at: string;
      kind: "streaming";
      command: string;
      sources: Citation[];
      status: string | null;
      text: string;
    };

export interface EntriesFromTurns {
  entries: Entry[];
  /** The next free entry ID, so the console can keep numbering new entries after these. */
  nextId: number;
}

/**
 * Each saved turn becomes a user entry followed by an ask entry, in order.
 * `firstId` is the first free entry ID. Impact results are never saved (spec 003, FR-H10).
 */
export function entriesFromTurns(
  turns: ConversationTurn[],
  conversationId: string,
  firstId: number,
): EntriesFromTurns {
  const entries: Entry[] = [];
  let id = firstId;
  for (const turn of turns) {
    entries.push({ id: id++, at: turn.created_at, kind: "user", text: turn.question });
    entries.push({
      id: id++,
      at: turn.created_at,
      kind: "ask",
      command: `/ask ${turn.question}`,
      response: {
        answer: turn.answer,
        citations: turn.citations,
        confidence: turn.confidence,
        conversation_id: conversationId,
      },
    });
  }
  return { entries, nextId: id };
}
