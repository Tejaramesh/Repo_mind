import { describe, expect, it } from "vitest";

import { parseRoute, repoHref } from "./router";

const ID = "7367fa7b-1234-4abc-9def-0123456789ab";

describe("parseRoute", () => {
  it("opens a repository page for a valid repository id", () => {
    expect(parseRoute(`#/repos/${ID}`)).toEqual({ name: "repo", repoId: ID });
  });

  it("ignores trailing path segments after the id", () => {
    expect(parseRoute(`#/repos/${ID}/extra`)).toEqual({ name: "repo", repoId: ID });
  });

  it("falls back to home for an empty hash", () => {
    expect(parseRoute("")).toEqual({ name: "home" });
    expect(parseRoute("#/")).toEqual({ name: "home" });
  });

  it("falls back to home when the id is not a UUID", () => {
    expect(parseRoute("#/repos/not-a-uuid")).toEqual({ name: "home" });
    expect(parseRoute("#/repos/")).toEqual({ name: "home" });
    expect(parseRoute(`#/repos/${ID}x`)).toEqual({ name: "home" });
  });

  it("round-trips through repoHref", () => {
    expect(parseRoute(repoHref(ID))).toEqual({ name: "repo", repoId: ID });
  });
});
