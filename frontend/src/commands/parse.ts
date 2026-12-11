// Slash-command parser for the repository console. Pure functions only, so every guardrail is
// testable without rendering. The backend enforces the same limits; these checks give a clear
// message before a request is sent.

export const MAX_QUESTION_CHARS = 1000;
export const MAX_PATH_CHARS = 300;

export const HELP_TEXT =
  "Commands:\n" +
  "/ask <question>      ask about this repository\n" +
  "/impact <file path>  list files that depend on a file (any indexed file)\n" +
  "/help                show this list";

export type Command =
  | { kind: "ask"; question: string }
  | { kind: "impact"; filePath: string }
  | { kind: "help" }
  | { kind: "error"; message: string };

function error(message: string): Command {
  return { kind: "error", message };
}

export function parseCommand(raw: string): Command {
  const input = raw.trim();
  if (input === "") {
    return error("Type a command. Start with /ask or /impact, or type /help.");
  }
  if (!input.startsWith("/")) {
    return error("Commands start with /. Use /ask <question> or /impact <file path>.");
  }

  const body = input.slice(1);
  const space = body.search(/\s/);
  const name = (space === -1 ? body : body.slice(0, space)).toLowerCase();
  const argument = space === -1 ? "" : body.slice(space + 1).trim();

  switch (name) {
    case "":
    case "help":
      return { kind: "help" };

    case "ask": {
      if (argument === "") {
        return error("Add a question after /ask, for example: /ask how is the config loaded?");
      }
      if (argument.length > MAX_QUESTION_CHARS) {
        return error(`Questions can be at most ${MAX_QUESTION_CHARS} characters.`);
      }
      return { kind: "ask", question: argument };
    }

    case "impact": {
      if (argument === "") {
        return error("Add a file path after /impact, for example: /impact src/index.ts");
      }
      if (argument.length > MAX_PATH_CHARS) {
        return error(`File paths can be at most ${MAX_PATH_CHARS} characters.`);
      }
      if (/[\r\n]/.test(argument)) {
        return error("A file path must fit on one line.");
      }
      if (argument.split(/[\\/]/).includes("..")) {
        return error("File paths cannot contain '..'.");
      }
      return { kind: "impact", filePath: argument };
    }

    default:
      return error(`Unknown command /${name}. Try /ask, /impact, or /help.`);
  }
}
