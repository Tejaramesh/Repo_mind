// The single typed client for the backend (T049). Components never call fetch directly.

const BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? "";
const SESSION_KEY = "repomind.session";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function apiUrl(path: string): string {
  return `${BASE_URL}${path}`;
}

let unauthorizedHandler: (() => void) | null = null;

/** Called on any 401 so the app can return to sign-in (sign-in expiry, FR-001). */
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function getSessionToken(): string | null {
  return sessionStorage.getItem(SESSION_KEY);
}

export function setSessionToken(token: string): void {
  sessionStorage.setItem(SESSION_KEY, token);
}

export function clearSessionToken(): void {
  sessionStorage.removeItem(SESSION_KEY);
}

export async function apiRequest<T>(
  method: "GET" | "POST" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getSessionToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (response.ok) {
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  }
  throw await failure(response);
}

/** Builds the ApiError for a non-2xx response and runs the 401 handler. */
async function failure(response: Response): Promise<ApiError> {
  let code = "http_error";
  let message = response.statusText || "Request failed";
  try {
    const envelope = (await response.json()) as { error?: string; message?: string };
    code = envelope.error ?? code;
    message = envelope.message ?? message;
  } catch {
    // Body was not JSON; keep the defaults.
  }
  if (response.status === 401 && unauthorizedHandler) {
    unauthorizedHandler();
  }
  return new ApiError(response.status, code, message);
}

/** One server-sent event from a streamed response. `type` names the event (spec 004). */
export interface StreamFrame {
  type: string;
  [key: string]: unknown;
}

/**
 * Splits complete server-sent-event frames out of `buffer`. The unfinished tail is returned as `rest`
 * so the next network chunk can complete it.
 */
export function parseSseFrames(buffer: string): { frames: StreamFrame[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const frames: StreamFrame[] = [];
  for (const part of parts) {
    const data = part
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice("data:".length).trimStart())
      .join("\n");
    if (data !== "") {
      frames.push(JSON.parse(data) as StreamFrame);
    }
  }
  return { frames, rest };
}

/**
 * POSTs a JSON body and calls `onFrame` for each server-sent event as it arrives. Refusals that happen
 * before the stream starts (a bad repo, a rate limit) reject with an ApiError, like apiRequest.
 */
export async function streamPost(
  path: string,
  body: unknown,
  onFrame: (frame: StreamFrame) => void,
): Promise<void> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  const token = getSessionToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    throw await failure(response);
  }
  if (!response.body) {
    throw new ApiError(500, "no_stream", "The server did not return an answer stream.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSseFrames(buffer);
    buffer = parsed.rest;
    parsed.frames.forEach(onFrame);
  }
  // A final frame may lack its blank-line terminator; flush it.
  const tail = parseSseFrames(`${buffer}${decoder.decode()}\n\n`);
  tail.frames.forEach(onFrame);
}
