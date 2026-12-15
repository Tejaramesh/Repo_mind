import { afterEach, describe, expect, it } from "vitest";

import { applyTheme, currentTheme, THEME_KEY } from "./theme";

describe("theme", () => {
  afterEach(() => {
    document.documentElement.classList.remove("dark");
    localStorage.clear();
  });

  it("applies dark by toggling the html class and stores the choice", () => {
    applyTheme("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(currentTheme()).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  });

  it("switches back to light and stores it", () => {
    applyTheme("dark");
    applyTheme("light");
    expect(currentTheme()).toBe("light");
    expect(localStorage.getItem(THEME_KEY)).toBe("light");
  });
});
