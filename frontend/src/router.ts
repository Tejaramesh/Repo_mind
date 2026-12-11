// Hash-based routing (no extra dependency). Routes: "#/" home and "#/repos/<repo id>".
import { useEffect, useState } from "react";

export type Route = { name: "home" } | { name: "repo"; repoId: string };

const REPO_PREFIX = "#/repos/";
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function parseRoute(hash: string): Route {
  if (hash.startsWith(REPO_PREFIX)) {
    const id = hash.slice(REPO_PREFIX.length).split("/")[0] ?? "";
    if (UUID_PATTERN.test(id)) {
      return { name: "repo", repoId: id };
    }
  }
  return { name: "home" };
}

export function repoHref(repoId: string): string {
  return `${REPO_PREFIX}${repoId}`;
}

export function useRoute(): Route {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return parseRoute(hash);
}
