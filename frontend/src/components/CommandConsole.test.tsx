import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";

import { MAX_PATH_CHARS, MAX_QUESTION_CHARS } from "../commands/parse";
import { CommandConsole } from "./CommandConsole";

const REPO = "7367fa7b-1234-4abc-9def-0123456789ab";

function send(text: string) {
  fireEvent.change(screen.getByLabelText("Command input"), { target: { value: text } });
  fireEvent.submit(screen.getByRole("form", { name: "Command" }));
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("CommandConsole", () => {
  let fetchMock: MockInstance<typeof fetch>;

  beforeEach(() => {
    fetchMock = vi.spyOn(globalThis, "fetch");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  describe("positive cases", () => {
    it("/ask sends the repository id and trimmed question, then shows the answer and sources", async () => {
      fetchMock.mockResolvedValue(
        jsonResponse({
          answer: "It loads config from env.",
          citations: [{ file_path: "app/config.py", start_line: 1, end_line: 9, excerpt: "x" }],
          confidence: "high",
        }),
      );
      render(<CommandConsole repoId={REPO} ready />);

      send("  /ask how is config loaded?  ");

      expect(await screen.findByText("It loads config from env.")).toBeTruthy();
      expect(screen.getByRole("button", { name: "app/config.py:1-9" })).toBeTruthy();
      expect(screen.getByText("high confidence")).toBeTruthy();
      const [url, init] = fetchMock.mock.calls[0] ?? [];
      expect(String(url)).toMatch(/\/ask$/);
      expect(JSON.parse((init as RequestInit).body as string)).toEqual({
        repo_id: REPO,
        question: "how is config loaded?",
      });
    });

    it("/impact lists dependents without depth labels", async () => {
      fetchMock.mockResolvedValue(
        jsonResponse({
          repo_id: REPO,
          file_path: "pkg/core.py",
          analysis_scope: "file_level",
          scope_note: "File-level only.",
          dependency_info: "available",
          dependents: [
            { file_path: "pkg/service.py", depth: 1 },
            { file_path: "app.py", depth: 2 },
          ],
          explanation: "core is used by the service.",
          explanation_available: true,
        }),
      );
      render(<CommandConsole repoId={REPO} ready />);

      send("/impact pkg/core.py");

      expect(await screen.findByText("pkg/service.py")).toBeTruthy();
      expect(screen.getByText("app.py")).toBeTruthy();
      expect(screen.queryByText(/^depth \d/)).toBeNull();
      expect(screen.getByText("core is used by the service.")).toBeTruthy();
    });

    it("/help shows the command list without calling the server", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("/help");
      expect(await screen.findByText(/Commands:/)).toBeTruthy();
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("example buttons fill the input with the command name", () => {
      render(<CommandConsole repoId={REPO} ready />);
      fireEvent.click(screen.getByRole("button", { name: "/impact" }));
      expect((screen.getByLabelText("Command input") as HTMLInputElement).value).toBe("/impact ");
    });
  });

  describe("negative and guardrail cases (no server call)", () => {
    it("blocks every command while the repository is not ready", async () => {
      render(<CommandConsole repoId={REPO} ready={false} />);
      const input = screen.getByLabelText("Command input") as HTMLInputElement;
      expect(input.disabled).toBe(true);
      expect((screen.getByRole("button", { name: "Run" }) as HTMLButtonElement).disabled).toBe(true);
      fireEvent.submit(screen.getByRole("form", { name: "Command" }));
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("shows a clear error for plain text and does not call the server", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("what does this repo do");
      expect((await screen.findByRole("alert")).textContent).toContain("Commands start with /");
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("ignores a blank submit: no message, no error, no request", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("   ");
      expect(screen.queryByRole("alert")).toBeNull();
      expect(screen.queryByText("(empty)")).toBeNull();
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("rejects /ask with no question", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("/ask");
      expect((await screen.findByRole("alert")).textContent).toContain("Add a question");
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("rejects /impact with no path", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("/impact");
      expect((await screen.findByRole("alert")).textContent).toContain("Add a file path");
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("names an unknown command", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("/delete everything");
      expect((await screen.findByRole("alert")).textContent).toContain("Unknown command /delete");
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("refuses a question one character over the limit", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send(`/ask ${"q".repeat(MAX_QUESTION_CHARS + 1)}`);
      expect((await screen.findByRole("alert")).textContent).toContain("at most");
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("refuses a path one character over the limit", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send(`/impact ${"a".repeat(MAX_PATH_CHARS - 2)}.py`);
      expect((await screen.findByRole("alert")).textContent).toContain("at most");
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("refuses path traversal", async () => {
      render(<CommandConsole repoId={REPO} ready />);
      send("/impact ../../secrets.py");
      expect((await screen.findByRole("alert")).textContent).toContain("'..'");
      expect(fetchMock).not.toHaveBeenCalled();
    });
  });

  describe("server errors shown to the user", () => {
    it("shows the rate-limit message from the server", async () => {
      fetchMock.mockResolvedValue(
        jsonResponse({ error: "rate_limited", message: "Too many questions. Wait 30 seconds." }, 429),
      );
      render(<CommandConsole repoId={REPO} ready />);
      send("/ask what is this?");
      expect((await screen.findByRole("alert")).textContent).toBe("Too many questions. Wait 30 seconds.");
    });

    it("shows the not-available message when the repository is not visible to the user", async () => {
      fetchMock.mockResolvedValue(
        jsonResponse({ error: "repo_not_available", message: "This repository is not available to you." }, 404),
      );
      render(<CommandConsole repoId={REPO} ready />);
      send("/impact src/a.py");
      await waitFor(() =>
        expect((screen.getByRole("alert") as HTMLElement).textContent).toBe(
          "This repository is not available to you.",
        ),
      );
    });
  });
});
