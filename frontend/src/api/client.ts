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
  throw new ApiError(response.status, code, message);
}
