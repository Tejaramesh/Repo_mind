import { ApiError } from "../api/client";

/** The backend's own message for API errors; a generic line for anything else. */
export function messageOf(err: unknown): string {
  if (err instanceof ApiError) {
    return err.message;
  }
  return "Something went wrong. Try again.";
}
