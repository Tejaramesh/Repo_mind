import { describe, expect, it } from "vitest";

import type { ConversationTurn } from "../api/types";
import { entriesFromTurns } from "./conversationEntries";

const CONVERSATION = "c1";

const turns: ConversationTurn[] = [
  {
    id: "t1",
    question: "What does greet do?",
    answer: "It greets.",
    citations: [{ file_path: "app/main.py", start_line: 3, end_line: 9, excerpt: "def greet" }],
    confidence: "high",
    created_at: "2026-12-15T10:00:00Z",
  },
  {
    id: "t2",
    question: "How is the moon colonised?",
    answer: "I don't have enough information in this repo.",
    citations: [],
    confidence: null,
    created_at: "2026-12-15T10:05:00Z",
  },
];

describe("entriesFromTurns", () => {
  it("turns each saved question and answer into a user entry followed by an ask entry, in order", () => {
    const { entries } = entriesFromTurns(turns, CONVERSATION, 1);
    expect(entries.map((e) => e.kind)).toEqual(["user", "ask", "user", "ask"]);
    expect(entries[0]).toMatchObject({ kind: "user", text: "What does greet do?", at: "2026-12-15T10:00:00Z" });
    expect(entries[1]).toMatchObject({
      kind: "ask",
      command: "/ask What does greet do?",
      response: {
        answer: "It greets.",
        confidence: "high",
        conversation_id: CONVERSATION,
      },
    });
  });

  it("keeps the fallback answer with no confidence", () => {
    const { entries } = entriesFromTurns(turns, CONVERSATION, 1);
    const fallback = entries[3];
    expect(fallback).toMatchObject({ kind: "ask", response: { confidence: null, citations: [] } });
  });

  it("numbers entries from the first free ID and reports the next free ID", () => {
    const { entries, nextId } = entriesFromTurns(turns, CONVERSATION, 7);
    expect(entries.map((e) => e.id)).toEqual([7, 8, 9, 10]);
    expect(nextId).toBe(11);
  });

  it("returns no entries for a conversation without turns", () => {
    expect(entriesFromTurns([], CONVERSATION, 4)).toEqual({ entries: [], nextId: 4 });
  });
});
