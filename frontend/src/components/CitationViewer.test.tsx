import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { CitationViewer } from "./CitationViewer";

const citation = {
  file_path: "app/auth.py",
  start_line: 12,
  end_line: 40,
  excerpt: "def check_token(token): return True",
};

describe("CitationViewer", () => {
  afterEach(() => cleanup());

  it("opens to show the excerpt, file path, and line range", () => {
    render(<CitationViewer citation={citation} />);
    expect(screen.queryByText(citation.excerpt)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "app/auth.py:12-40" }));

    expect(screen.getByText(citation.excerpt)).toBeTruthy();
    expect(screen.getAllByText("app/auth.py:12-40").length).toBe(2);
  });

  it("renders the excerpt as text, not markup", () => {
    const hostile = { ...citation, excerpt: "<img src=x onerror=alert(1)>" };
    const { container } = render(<CitationViewer citation={hostile} />);
    fireEvent.click(screen.getByRole("button", { name: "app/auth.py:12-40" }));

    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(hostile.excerpt)).toBeTruthy();
  });
});
