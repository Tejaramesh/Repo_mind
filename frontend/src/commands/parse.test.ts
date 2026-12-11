import { describe, expect, it } from "vitest";

import { MAX_PATH_CHARS, MAX_QUESTION_CHARS, parseCommand } from "./parse";

describe("parseCommand: valid input", () => {
  it("parses /ask with a question", () => {
    expect(parseCommand("/ask how is config loaded?")).toEqual({
      kind: "ask",
      question: "how is config loaded?",
    });
  });

  it("parses /impact with a file path", () => {
    expect(parseCommand("/impact src/index.ts")).toEqual({
      kind: "impact",
      filePath: "src/index.ts",
    });
  });

  it("ignores case in the command name", () => {
    expect(parseCommand("/ASK what is this?")).toEqual({ kind: "ask", question: "what is this?" });
    expect(parseCommand("/Impact app.py")).toEqual({ kind: "impact", filePath: "app.py" });
  });

  it("trims surrounding whitespace", () => {
    expect(parseCommand("   /impact   pkg/core.py   ")).toEqual({
      kind: "impact",
      filePath: "pkg/core.py",
    });
  });

  it("turns a line break after /ask into a normal space-separated question", () => {
    expect(parseCommand("/ask\nhow does it work")).toEqual({
      kind: "ask",
      question: "how does it work",
    });
  });

  it("accepts a question at exactly the maximum length", () => {
    const question = "q".repeat(MAX_QUESTION_CHARS);
    expect(parseCommand(`/ask ${question}`)).toEqual({ kind: "ask", question });
  });

  it("accepts a path at exactly the maximum length", () => {
    const filePath = `${"a".repeat(MAX_PATH_CHARS - 3)}.py`;
    expect(parseCommand(`/impact ${filePath}`)).toEqual({ kind: "impact", filePath });
  });

  it("treats /help and a lone slash as help", () => {
    expect(parseCommand("/help")).toEqual({ kind: "help" });
    expect(parseCommand("/")).toEqual({ kind: "help" });
  });
});

describe("parseCommand: invalid input (negative cases)", () => {
  it("rejects an empty or blank line", () => {
    expect(parseCommand("").kind).toBe("error");
    expect(parseCommand("    ").kind).toBe("error");
  });

  it("rejects plain text without a slash", () => {
    const result = parseCommand("what does this repo do");
    expect(result.kind).toBe("error");
    if (result.kind === "error") {
      expect(result.message).toContain("Commands start with /");
    }
  });

  it("rejects /ask with no question, including only spaces", () => {
    expect(parseCommand("/ask").kind).toBe("error");
    expect(parseCommand("/ask    ").kind).toBe("error");
  });

  it("rejects /impact with no path", () => {
    expect(parseCommand("/impact").kind).toBe("error");
    expect(parseCommand("/impact   ").kind).toBe("error");
  });

  it("rejects an unknown command and names it", () => {
    const result = parseCommand("/delete everything");
    expect(result.kind).toBe("error");
    if (result.kind === "error") {
      expect(result.message).toContain("/delete");
    }
  });

  it("rejects a question one character over the limit", () => {
    const result = parseCommand(`/ask ${"q".repeat(MAX_QUESTION_CHARS + 1)}`);
    expect(result.kind).toBe("error");
  });

  it("rejects a path one character over the limit", () => {
    const result = parseCommand(`/impact ${"a".repeat(MAX_PATH_CHARS - 2)}.py`);
    expect(result.kind).toBe("error");
    if (result.kind === "error") {
      expect(result.message).toContain("at most");
    }
  });

  it("passes any path through, so the server decides whether the file is indexed", () => {
    expect(parseCommand("/impact index.html")).toEqual({ kind: "impact", filePath: "index.html" });
    expect(parseCommand("/impact README.md")).toEqual({ kind: "impact", filePath: "README.md" });
  });

  it("accepts a real file name that contains spaces", () => {
    expect(parseCommand("/impact tests/test_login copy.py")).toEqual({
      kind: "impact",
      filePath: "tests/test_login copy.py",
    });
    expect(parseCommand("/impact tests/test_login copy 2.py")).toEqual({
      kind: "impact",
      filePath: "tests/test_login copy 2.py",
    });
  });

  it("accepts files of any type, including HTML, CSS, JSON, and files with no extension", () => {
    for (const filePath of ["web/index.html", "styles/site.CSS", "config.json", "Makefile", "image.png"]) {
      expect(parseCommand(`/impact ${filePath}`), filePath).toEqual({ kind: "impact", filePath });
    }
  });

  it("keeps the same path in any letter case", () => {
    expect(parseCommand("/impact Pkg/Core.PY")).toEqual({ kind: "impact", filePath: "Pkg/Core.PY" });
    expect(parseCommand("/impact src/App.Ts")).toEqual({ kind: "impact", filePath: "src/App.Ts" });
  });

  it("rejects path traversal with forward or back slashes", () => {
    expect(parseCommand("/impact ../secrets.py").kind).toBe("error");
    expect(parseCommand("/impact src/../../etc/passwd").kind).toBe("error");
    expect(parseCommand("/impact src\\..\\config.py").kind).toBe("error");
  });

  it("allows a file name that only contains dots, such as a dotfile", () => {
    expect(parseCommand("/impact .eslintrc.js")).toEqual({
      kind: "impact",
      filePath: ".eslintrc.js",
    });
  });

  it("rejects a path with a line break inside it", () => {
    expect(parseCommand("/impact src/a.py\nsrc/b.py").kind).toBe("error");
  });
});
