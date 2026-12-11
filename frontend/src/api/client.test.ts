import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest, clearSessionToken, setSessionToken } from "./client";

describe("api client", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    clearSessionToken();
  });

  it("sends the Bearer header from sessionStorage", async () => {
    setSessionToken("abc.def");
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ owner_login: "x" }), { status: 200 }));

    await apiRequest("GET", "/me");

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect((init.headers as Record<string, string>)["Authorization"]).toBe("Bearer abc.def");
  });

  it("maps the error envelope to ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ error: "unauthenticated", message: "Sign in again." }), {
        status: 401,
      }),
    );

    await expect(apiRequest("GET", "/me")).rejects.toMatchObject({
      status: 401,
      code: "unauthenticated",
      message: "Sign in again.",
    });
    await expect(apiRequest("GET", "/me")).rejects.toBeInstanceOf(ApiError);
  });

  it("never sends an owner_id in a request body (FR-002)", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify({ job_id: "j", repo_id: "r" }), { status: 202 }));

    await apiRequest("POST", "/ingest", { url: "https://github.com/a/b", authorization_confirmed: true });

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(String(init.body)).not.toContain("owner_id");
  });
});
