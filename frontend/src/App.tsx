import { useEffect, useRef, useState } from "react";

import {
  apiRequest,
  clearSessionToken,
  getSessionToken,
  setSessionToken,
  setUnauthorizedHandler,
} from "./api/client";
import { JobStatus } from "./components/JobStatus";
import { RepoList } from "./components/RepoList";
import { RepoPage } from "./components/RepoPage";
import { RepoUrlForm } from "./components/RepoUrlForm";
import { RetentionNotice } from "./components/RetentionNotice";
import { SignIn } from "./components/SignIn";
import { messageOf } from "./components/errors";
import { repoHref, useRoute } from "./router";

interface ExchangeResponse {
  session_token: string;
}

function Brand() {
  return (
    <div className="flex items-center gap-3">
      <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-500 text-sm font-bold text-white shadow-lg shadow-indigo-900/40">
        R
      </span>
      <div>
        <h1 className="text-lg font-semibold tracking-tight text-white">RepoMind</h1>
        <p className="text-xs text-slate-400">Cited answers from public code</p>
      </div>
    </div>
  );
}

export function App() {
  const route = useRoute();
  const [signedIn, setSignedIn] = useState<boolean>(() => getSessionToken() !== null);
  const [signInError, setSignInError] = useState<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const exchangedRef = useRef(false);

  // Return to sign-in whenever the backend rejects the session (expiry, revocation).
  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSessionToken();
      setSignedIn(false);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  // Exchange the one-time ?code= from the GitHub callback for a session token.
  useEffect(() => {
    if (exchangedRef.current) {
      return;
    }
    const code = new URLSearchParams(window.location.search).get("code");
    if (!code) {
      return;
    }
    exchangedRef.current = true;
    window.history.replaceState({}, "", window.location.pathname);
    apiRequest<ExchangeResponse>("POST", "/auth/exchange", { code })
      .then((result) => {
        setSessionToken(result.session_token);
        setSignedIn(true);
      })
      .catch((err) => setSignInError(messageOf(err)));
  }, []);

  if (!signedIn) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center px-6 py-16">
        <div className="w-full max-w-md space-y-8">
          <div className="flex justify-center">
            <Brand />
          </div>
          <SignIn error={signInError} />
          <RetentionNotice />
        </div>
      </div>
    );
  }

  if (route.name === "repo") {
    return <RepoPage key={route.repoId} repoId={route.repoId} />;
  }

  return (
    <div className="min-h-screen">
      <div className="mx-auto max-w-5xl space-y-10 px-6 py-10">
        <header className="flex items-center justify-between">
          <Brand />
          <button
            type="button"
            className="btn-ghost"
            onClick={() => {
              // Revoke the session on the server first, then drop it from this browser.
              // A failed call still signs out here; the server session then expires on its own.
              apiRequest("POST", "/auth/logout").catch(() => undefined).finally(() => {
                clearSessionToken();
                setSignedIn(false);
              });
            }}
          >
            Sign out
          </button>
        </header>

        <section className="space-y-3 pt-4">
          <p className="eyebrow">Ask any codebase</p>
          <h2 className="text-4xl font-semibold tracking-tight text-white sm:text-5xl">
            Answers grounded in the <span className="bg-gradient-to-r from-indigo-300 to-violet-300 bg-clip-text text-transparent">actual code</span>.
          </h2>
          <p className="max-w-2xl text-base text-slate-400">
            Paste a public GitHub URL. RepoMind indexes it in the background, then answers questions with the
            exact file and line numbers behind each claim.
          </p>
        </section>

        <section className="card space-y-5 p-6 sm:p-7">
          <div>
            <h3 className="text-lg font-semibold text-white">Add a repository</h3>
            <p className="mt-1 text-sm text-slate-400">Indexing runs in the background. You can leave this page.</p>
          </div>
          <RepoUrlForm
            onQueued={(result) => {
              setJobId(result.job_id);
            }}
          />
          {jobId ? (
            <JobStatus
              key={jobId}
              jobId={jobId}
              onFinished={() => setRefreshKey((k) => k + 1)}
            />
          ) : null}
        </section>

        <section className="space-y-4">
          <div>
            <h3 className="text-lg font-semibold text-white">Your repositories</h3>
            <p className="text-sm text-slate-400">Open a ready repository to ask questions and run impact analysis.</p>
          </div>
          <RepoList
            selectedId={null}
            refreshKey={refreshKey}
            onSelect={(repoId) => {
              window.location.hash = repoHref(repoId);
            }}
            onDeleted={() => {}}
          />
        </section>

        <RetentionNotice />
      </div>
    </div>
  );
}
