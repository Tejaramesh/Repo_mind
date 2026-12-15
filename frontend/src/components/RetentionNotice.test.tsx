import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RetentionNotice } from "./RetentionNotice";

describe("RetentionNotice", () => {
  afterEach(() => cleanup());

  it("states that indexed data and saved conversations persist until deleted", () => {
    render(<RetentionNotice apiBaseUrl="" />);
    expect(screen.getByText(/conversations you save, persist until you delete/)).toBeTruthy();
  });

  it("shows the configured backend URL in the footer", () => {
    render(<RetentionNotice apiBaseUrl="https://api.example.test" />);
    expect(screen.getByText("Backend: https://api.example.test")).toBeTruthy();
  });

  it("says same origin when no backend URL is configured", () => {
    render(<RetentionNotice apiBaseUrl="" />);
    expect(screen.getByText("Backend: same origin")).toBeTruthy();
  });
});
