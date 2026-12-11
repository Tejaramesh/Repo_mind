import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DeleteRepoButton } from "./DeleteRepoButton";

describe("DeleteRepoButton", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("requires confirmation before DELETE is called", () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    render(<DeleteRepoButton repoId="r1" label="acme/tool" onDeleted={() => {}} />);

    fireEvent.click(screen.getByRole("button", { name: "Delete indexed data" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("calls DELETE after confirming and reports success", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ deleted: true, repo_id: "r1" }), { status: 200 }));
    const onDeleted = vi.fn();
    render(<DeleteRepoButton repoId="r1" label="acme/tool" onDeleted={onDeleted} />);

    fireEvent.click(screen.getByRole("button", { name: "Delete indexed data" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

    await waitFor(() => expect(onDeleted).toHaveBeenCalledWith("r1"));
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(String(url)).toMatch(/\/repos\/r1$/);
    expect((init as RequestInit).method).toBe("DELETE");
    expect((await screen.findByRole("status")).textContent).toContain("was not changed");
  });

  it("shows deletion_failed when the backend cannot delete", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: "deletion_failed",
          message: "Deletion did not complete. Your indexed data was not removed. Try again.",
        }),
        { status: 500 },
      ),
    );
    const onDeleted = vi.fn();
    render(<DeleteRepoButton repoId="r1" label="acme/tool" onDeleted={onDeleted} />);

    fireEvent.click(screen.getByRole("button", { name: "Delete indexed data" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

    expect((await screen.findByRole("status")).textContent).toBe(
      "Deletion did not complete. Your indexed data was not removed. Try again.",
    );
    expect(onDeleted).not.toHaveBeenCalled();
  });
});
