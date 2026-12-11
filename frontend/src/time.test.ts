import { describe, expect, it } from "vitest";

import { formatIST } from "./time";

describe("formatIST", () => {
  it("shows UTC instants in India Standard Time (UTC+5:30)", () => {
    // 04:43 UTC is 10:13 IST on the same day.
    const text = formatIST("2026-12-11T04:43:00Z");
    expect(text).toContain("10:13");
    expect(text.endsWith("IST")).toBe(true);
  });

  it("returns a dash for missing or invalid input", () => {
    expect(formatIST(null)).toBe("—");
    expect(formatIST("not a date")).toBe("—");
  });
});
