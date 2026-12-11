import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RepoUrlForm } from "./RepoUrlForm";

function fillUrl(url: string) {
  fireEvent.change(screen.getByRole("textbox"), { target: { value: url } });
}

describe("RepoUrlForm", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("does nothing until the authorization checkbox is checked", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    render(<RepoUrlForm onQueued={() => {}} />);
    fillUrl("https://github.com/acme/tool");

    const button = screen.getByRole("button", { name: "Index repository" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.submit(screen.getByRole("form", { name: "Index a repository" }));

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends authorization_confirmed true only after the box is checked", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(
        new Response(JSON.stringify({ job_id: "j1", repo_id: "r1", status: "queued" }), {
          status: 202,
        }),
      );
    const onQueued = vi.fn();
    render(<RepoUrlForm onQueued={onQueued} />);
    fillUrl(" https://github.com/acme/tool ");
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Index repository" }));

    await waitFor(() => expect(onQueued).toHaveBeenCalledTimes(1));
    const [, init] = (fetchMock.mock.calls[0] ?? []) as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({
      url: "https://github.com/acme/tool",
      authorization_confirmed: true,
    });
    expect(onQueued.mock.calls[0]?.[0]).toEqual({ job_id: "j1", repo_id: "r1", status: "queued" });
  });

  it("shows the backend message when the repository is refused", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({ error: "repo_not_public", message: "This repository is not public." }),
        { status: 404 },
      ),
    );
    render(<RepoUrlForm onQueued={() => {}} />);
    fillUrl("https://github.com/acme/private");
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Index repository" }));

    expect((await screen.findByRole("alert")).textContent).toBe("This repository is not public.");
  });
});
