interface Props {
  apiBaseUrl?: string;
}

/** FR-036: indexed data persists until the user deletes it. Shown on every page (FR-036). */
export function RetentionNotice({ apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "" }: Props) {
  return (
    <footer className="border-t border-white/10 pt-5 text-xs leading-relaxed text-slate-500">
      <p>
        Indexed data for repositories you add persists until you delete it. Deleting removes
        RepoMind&apos;s copy only.
      </p>
      <p className="mt-1 font-mono text-slate-600">Backend: {apiBaseUrl || "same origin"}</p>
    </footer>
  );
}
