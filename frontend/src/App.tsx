import { useEffect, useRef, useState } from "react";

import {
  apiRequest,
  clearSessionToken,
  getSessionToken,
  setSessionToken,
  setUnauthorizedHandler,
} from "./api/client";
import { AppHeader } from "./components/AppHeader";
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

  function signOut() {
    // Revoke the session on the server first, then drop it from this browser.
    // A failed call still signs out here; the server session then expires on its own.
    apiRequest("POST", "/auth/logout")
      .catch(() => undefined)
      .finally(() => {
        clearSessionToken();
        setSignedIn(false);
      });
  }

  if (!signedIn) {
    return (
      <div className="flex min-h-screen flex-col">
        <AppHeader width="fluid" />
        <div className="flex flex-1 flex-col items-center justify-center px-6 py-12">
        <div className="w-full max-w-md space-y-8">
          <SignIn error={signInError} />
          <RetentionNotice />
        </div>
        </div>
      </div>
    );
  }

  if (route.name === "repo") {
    return (
      <div className="flex min-h-screen flex-col">
        <AppHeader onSignOut={signOut} width="fluid" />
        <RepoPage key={route.repoId} repoId={route.repoId} />
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <AppHeader onSignOut={signOut} width="fluid" />
      <div className="mx-auto max-w-5xl space-y-10 px-6 py-10">

        <section className="space-y-3 pt-4">
          <p className="eyebrow">Ask any codebase</p>
          <h2 className="text-4xl font-semibold tracking-tight text-ink sm:text-5xl">
            Answers grounded in the <span className="text-accent-text">actual code</span>.
          </h2>
          <p className="max-w-2xl text-base text-ink-3">
            Paste a public GitHub URL. RepoMind indexes it in the background, then answers questions with the
            exact file and line numbers behind each claim.
          </p>
        </section>

        <section className="card space-y-5 p-6 sm:p-7">
          <div>
            <h3 className="text-lg font-semibold text-ink">Add a repository</h3>
            <p className="mt-1 text-sm text-ink-3">Indexing runs in the background. You can leave this page.</p>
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
            <h3 className="text-lg font-semibold text-ink">Your repositories</h3>
            <p className="text-sm text-ink-3">Open a ready repository to ask questions and run impact analysis.</p>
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
