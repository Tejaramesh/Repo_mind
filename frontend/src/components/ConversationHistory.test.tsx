import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";

import type { ConversationDetail, ConversationSummary } from "../api/types";
import { ConversationHistory } from "./ConversationHistory";

const REPO = "7367fa7b-1234-4abc-9def-0123456789ab";

const SUMMARIES: ConversationSummary[] = [
  {
    id: "c2",
    title: "How is config loaded?",
    created_at: "2026-12-15T09:00:00Z",
    updated_at: "2026-12-15T11:00:00Z",
    turn_count: 1,
  },
  {
    id: "c1",
    title: "What does greet do?",
    created_at: "2026-12-14T09:00:00Z",
    updated_at: "2026-12-14T10:00:00Z",
    turn_count: 3,
  },
];

const DETAIL: ConversationDetail = {
  id: "c1",
  repo_id: REPO,
  title: "What does greet do?",
  created_at: "2026-12-14T09:00:00Z",
  updated_at: "2026-12-14T10:00:00Z",
  turns: [
    {
      id: "t1",
      question: "What does greet do?",
      answer: "It greets.",
      citations: [],
      confidence: "high",
      created_at: "2026-12-14T09:00:00Z",
    },
  ],
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("ConversationHistory", () => {
  let fetchMock: MockInstance<typeof fetch>;

  beforeEach(() => {
    fetchMock = vi.spyOn(globalThis, "fetch");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  describe("positive cases", () => {
    it("lists the repository's conversations from the server, in the order it returns them", async () => {
      fetchMock.mockResolvedValue(jsonResponse(SUMMARIES));
      render(<ConversationHistory repoId={REPO} activeId={null} onOpen={vi.fn()} onDeleted={vi.fn()} />);

      expect(await screen.findByText("How is config loaded?")).toBeTruthy();
      expect(screen.getByText("What does greet do?")).toBeTruthy();
      expect(screen.getByText(/3 questions/)).toBeTruthy();
      const [url] = fetchMock.mock.calls[0] ?? [];
      expect(String(url)).toMatch(new RegExp(`/repos/${REPO}/conversations$`));
    });

    it("opening a conversation loads its turns and passes them to the parent", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse(SUMMARIES)).mockResolvedValueOnce(jsonResponse(DETAIL));
      const onOpen = vi.fn();
      render(<ConversationHistory repoId={REPO} activeId={null} onOpen={onOpen} onDeleted={vi.fn()} />);

      fireEvent.click(await screen.findByRole("button", { name: /^What does greet do\?/ }));

      await waitFor(() => expect(onOpen).toHaveBeenCalledWith(DETAIL));
      const [url] = fetchMock.mock.calls[1] ?? [];
      expect(String(url)).toMatch(/\/conversations\/c1$/);
    });

    it("deleting a conversation after confirming removes it and tells the parent", async () => {
      fetchMock
        .mockResolvedValueOnce(jsonResponse(SUMMARIES))
        .mockResolvedValueOnce(new Response(null, { status: 204 }));
      const onDeleted = vi.fn();
      render(<ConversationHistory repoId={REPO} activeId={null} onOpen={vi.fn()} onDeleted={onDeleted} />);

      fireEvent.click(await screen.findByRole("button", { name: "Delete conversation: What does greet do?" }));
      const dialog = screen.getByRole("dialog", { name: "Confirm deletion" });
      expect(dialog.textContent).toContain("What does greet do?");
      fireEvent.click(within(dialog).getByRole("button", { name: "Confirm delete" }));

      await waitFor(() => expect(onDeleted).toHaveBeenCalledWith("c1"));
      expect(screen.queryByText("What does greet do?")).toBeNull();
      const [url, init] = fetchMock.mock.calls[1] ?? [];
      expect(String(url)).toMatch(/\/conversations\/c1$/);
      expect((init as RequestInit).method).toBe("DELETE");
    });
  });

  describe("negative cases", () => {
    it("says so when the repository has no saved conversations", async () => {
      fetchMock.mockResolvedValue(jsonResponse([]));
      render(<ConversationHistory repoId={REPO} activeId={null} onOpen={vi.fn()} onDeleted={vi.fn()} />);

      expect(await screen.findByText(/No saved conversations yet/)).toBeTruthy();
    });

    it("does not delete when the user cancels the confirmation", async () => {
      fetchMock.mockResolvedValue(jsonResponse(SUMMARIES));
      const onDeleted = vi.fn();
      render(<ConversationHistory repoId={REPO} activeId={null} onOpen={vi.fn()} onDeleted={onDeleted} />);

      fireEvent.click(await screen.findByRole("button", { name: "Delete conversation: What does greet do?" }));
      const dialog = screen.getByRole("dialog", { name: "Confirm deletion" });
      fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));

      expect(screen.queryByRole("dialog", { name: "Confirm deletion" })).toBeNull();
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(onDeleted).not.toHaveBeenCalled();
      expect(screen.getByText("What does greet do?")).toBeTruthy();
    });

    it("shows the server's message when the list cannot be loaded", async () => {
      fetchMock.mockResolvedValue(
        jsonResponse({ error: "repo_not_available", message: "This repository is not available to you." }, 404),
      );
      render(<ConversationHistory repoId={REPO} activeId={null} onOpen={vi.fn()} onDeleted={vi.fn()} />);

      expect(await screen.findByRole("alert")).toBeTruthy();
      expect(screen.getByText("This repository is not available to you.")).toBeTruthy();
    });
  });
});
