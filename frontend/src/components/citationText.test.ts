import { describe, expect, it } from "vitest";

import { displayText } from "./citationText";

describe("displayText", () => {
  it("removes complete citation markers", () => {
    expect(displayText("It loads config [0][2]. It greets [4].")).toBe("It loads config. It greets.");
  });

  it("hides a marker that is still arriving", () => {
    expect(displayText("It loads config [")).toBe("It loads config");
    expect(displayText("It loads config [12")).toBe("It loads config");
  });

  it("leaves ordinary brackets alone", () => {
    expect(displayText("Use arr[0] in code, then see the list.")).toBe("Use arr[0] in code, then see the list.");
  });
});
