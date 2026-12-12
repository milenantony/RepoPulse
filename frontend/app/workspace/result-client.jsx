"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useWorkspaceSession } from "../site-controls";
import { active, analysesUrl, dateLabel, label, repoName, request, resultPath, terminal } from "./api";
import { Status, WorkspaceAccess } from "./workspace-client";
import { Checklist, Comparison, Evidence, Readiness, Report, Trends } from "./result-views";

const views = {
  report: "Report", readiness: "Readiness", checklist: "Checklist",
  evidence: "Evidence", history: "Compare", trends: "Trends",
};

function Bookmark({ href }) {
  const [message, setMessage] = useState("");
  const [fallback, setFallback] = useState("");
  const fallbackInput = useRef(null);
  useEffect(() => {
    if (fallback) {
      fallbackInput.current.focus();
      fallbackInput.current.select();
    }
  }, [fallback]);

  async function copy() {
    const url = new URL(href, window.location.origin).href;
    try {
      await navigator.clipboard.writeText(url);
      setMessage("Link copied.");
    } catch {
      setFallback(url);
      setMessage("Select and copy this link.");
    }
  }
  return (
    <div className="app-bookmark">
      <button type="button" className="button secondary" onClick={copy}>Copy analysis link</button>
      {message && <p role="status">{message}</p>}
      {fallback && <input ref={fallbackInput} className="app-input" value={fallback} aria-label="Analysis bookmark URL" readOnly onFocus={(event) => event.currentTarget.select()} />}
    </div>
  );
}

function useAnalysis(base, revision) {
  const [state, setState] = useState({});
  useEffect(() => {
    let timer;
    const controller = new AbortController();
    const signal = controller.signal;
    async function poll(job) {
      try {
        const status = await request(`${base}status/`, { signal });
        if (signal.aborted) return;
        setState({ job, status, revision });
        if (active.has(status.status)) timer = setTimeout(() => poll(job), 2500);
      } catch (error) {
        if (signal.aborted) return;
        if ([401, 403, 404].includes(error.status)) {
          setState({ revision, error: error.status === 404 ? "This analysis is unavailable to your account." : error.message });
          return;
        }
        setState((previous) => ({ ...(previous.revision === revision ? previous : {}), revision, error: error.message }));
        timer = setTimeout(() => poll(job), 5000);
      }
    }
    request(base, { signal }).then(poll).catch((error) => {
      if (!signal.aborted) setState({ revision, error: error.status === 404 ? "This analysis is unavailable to your account." : error.message });
    });
    return () => { clearTimeout(timer); controller.abort(); };
  }, [base, revision]);
  return state.revision === revision ? state : {};
}

function SignedInResult({ id, view, evidence, token }) {
  const router = useRouter();
  const [revision, setRevision] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState("");
  const base = `${analysesUrl}${id}/`;
  const { job, status, error } = useAnalysis(base, revision);
  const href = resultPath(id, view, evidence);
  async function retry() {
    setRetrying(true);
    setRetryError("");
    try {
      await request(`${base}retry/`, { method: "POST", token });
      setRevision((current) => current + 1);
    } catch (failure) {
      setRetryError(failure.message);
    } finally {
      setRetrying(false);
    }
  }

  return (
    <>
      <Link className="app-back" href="/workspace/">Back to workspace</Link>
      {error && <p className="app-error" role="alert">{error}</p>}
      {!job || !status ? (!error && <p role="status">Loading analysis…</p>) : <>
        <header className="app-heading app-result-heading">
          <div><p className="app-meta">{label(job.mode)} analysis · {dateLabel(job.created_at)}</p><h1>{repoName(job.repository)}</h1></div>
          <Status value={status.status} />
        </header>
        <Bookmark key={href} href={href} />
        <section className="app-progress" aria-label="Run progress">
          <div className="app-section-head"><p role="status">{label(status.stage)}</p><p>{status.progress}%</p></div>
          <progress aria-label="Analysis progress" value={status.progress} max={100} />
          {(status.error || retryError) && <p className="app-error" role="alert">{retryError || status.error}</p>}
          {["pending", "partial", "failed"].includes(status.status) &&
            <button type="button" className="button secondary" onClick={retry} disabled={retrying}>{retrying ? "Retrying…" : "Retry analysis"}</button>}
        </section>
        {terminal.has(status.status) && (
          <div className="app-result-layout">
            <nav aria-label="Analysis views" className="app-result-nav">
              {Object.entries(views).map(([value, title]) => <Link key={value} href={resultPath(id, value)} scroll={false}
                aria-current={view === value ? "page" : undefined}>{title}</Link>)}
            </nav>
            <div className="app-result-content" key={`${view}:${revision}`}>
              {view === "report" && <Report id={id} base={base} />}
              {view === "readiness" && <Readiness id={id} base={base} />}
              {view === "checklist" && <Checklist id={id} base={base} token={token} />}
              {view === "evidence" && <Evidence base={base} evidence={evidence}
                openEvidence={(value) => router.push(resultPath(id, "evidence", value), { scroll: false })} />}
              {view === "history" && <Comparison base={base} job={job} />}
              {view === "trends" && <Trends id={id} base={base} />}
            </div>
          </div>
        )}
      </>}
    </>
  );
}

export function ResultClient({ id, view, evidence }) {
  const session = useWorkspaceSession();
  const section = Object.hasOwn(views, view) ? view : "report";
  if (!session) return <p role="status">Loading analysis…</p>;
  if (session.error) return <p role="alert" className="app-error">The workspace could not connect to Django. Reload to try again.</p>;
  if (!session.authenticated) return <WorkspaceAccess next={resultPath(id, section, evidence)} results />;
  return <SignedInResult id={id} view={section} evidence={evidence} token={session.csrfToken} />;
}
