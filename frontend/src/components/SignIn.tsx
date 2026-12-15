import { apiUrl } from "../api/client";

interface Props {
  error?: string | null;
}

export function SignIn({ error }: Props) {
  return (
    <section className="card space-y-6 p-8">
      <div className="space-y-2">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">Sign in to continue</h2>
        <p className="text-sm text-ink-3">
          Ask questions about public GitHub repositories, with answers grounded in the code.
        </p>
      </div>
      <a
        className="btn-primary w-full py-2.5"
        href={apiUrl("/auth/github/login")}
      >
        Sign in with GitHub
      </a>
      <p className="text-xs text-ink-3">
        Signing in uses your current GitHub login.{" "}
        <a
          className="text-accent-text underline decoration-accent/40 underline-offset-2 hover:text-accent-text"
          href="https://github.com/logout"
          target="_blank"
          rel="noreferrer"
        >
          Use a different GitHub account
        </a>{" "}
        (opens GitHub in a new tab).
      </p>
      {error ? (
        <p role="alert" className="alert-error">
          {error}
        </p>
      ) : null}
    </section>
  );
}
