"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useWorkspaceSession } from "../site-controls";
import { active, analysesUrl, dateLabel, label, repoName, request, resultPath } from "./api";

const statuses = ["pending", "queued", "running", "completed", "partial", "failed"];
const modes = ["standard", "quick"];
const emptyFilters = { repository: "", status: "", mode: "" };

export function WorkspaceAccess({ next = "/workspace/", results = false }) {
  return (
    <section className="app-panel app-access">
      <div>
        <h2>{results ? "Sign in to open this report" : "Open your saved workspace"}</h2>
        <p>Sign in to revisit reports, checklists, and comparisons.</p>
        <div className="actions">
          <a className="button primary" href={`/sign-in/?next=${encodeURIComponent(next)}`}>Sign in</a>
          <a className="button secondary" href={`/register/?next=${encodeURIComponent(next)}`}>Create an account</a>
        </div>
      </div>
      {!results && <div>
        <h2>Analyze as a guest</h2>
        <p>Run a one-time analysis. Leaving or refreshing clears the report.</p>
        <div className="actions"><Link className="button secondary" href="/guest">Start guest analysis</Link></div>
      </div>}
    </section>
  );
}

export function Status({ value }) {
  return <span className="app-status" data-status={value}>{label(value)}</span>;
}

function NewAnalysis({ token }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      const job = await request(analysesUrl, {
        method: "POST", token, body: { repository_url: data.get("repository_url").trim(), mode: data.get("mode") },
      });
      router.push(resultPath(job.id));
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
    }
  }

  return (
    <section className="app-panel app-create" aria-labelledby="new-run-title">
      <div><h2 id="new-run-title">New analysis</h2><p>Choose Quick for an evidence sample or Standard for specialist findings.</p></div>
      <form className="app-form" onSubmit={submit}>
        <label>Repository URL<input name="repository_url" type="url" required maxLength={200} placeholder="https://github.com/owner/repository" /></label>
        <label>Analysis mode<select name="mode" defaultValue="standard">{modes.map((mode) => <option key={mode} value={mode}>{label(mode)}</option>)}</select></label>
        <button className="button primary" disabled={busy}>{busy ? "Submitting…" : "Run analysis"}</button>
        {error && <p className="app-error" role="alert">{error}</p>}
      </form>
    </section>
  );
}

function DeleteRepository({ repository, runs, token, onDeleted, onClose }) {
  const dialog = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const hasActive = runs.some((run) => active.has(run.status));
  useEffect(() => { if (!dialog.current.open) dialog.current.showModal(); }, []);

  async function remove() {
    setBusy(true);
    setError("");
    try {
      const ids = runs.map((run) => run.id);
      await request(`${analysesUrl}repository/`, {
        method: "DELETE", token, body: { repository_url: repository, analysis_ids: ids },
      });
      onDeleted(ids);
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
    }
  }

  return (
    <dialog className="app-dialog" ref={dialog} aria-labelledby="delete-title" aria-describedby="delete-description"
      onClose={onClose} onCancel={(event) => { if (busy) event.preventDefault(); }}>
      <h2 id="delete-title">Delete saved repository?</h2>
      <p id="delete-description">{repoName(repository)} has {runs.length} saved {runs.length === 1 ? "run" : "runs"}. Deleting it removes those reports and checklist progress from RepoPulse.</p>
      {(hasActive || error) && <p className="app-error" role="alert">{error || "Wait for active runs to finish before deleting this repository."}</p>}
      <div className="actions">
        <button type="button" className="button secondary" autoFocus disabled={busy} onClick={() => dialog.current.close()}>Cancel</button>
        <button type="button" className="button app-danger" disabled={busy || hasActive} onClick={remove}>{busy ? "Deleting…" : "Delete saved runs"}</button>
      </div>
    </dialog>
  );
}

function SavedRuns({ token }) {
  const [runs, setRuns] = useState(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [filters, setFilters] = useState(emptyFilters);
  const [target, setTarget] = useState(null);
  const [message, setMessage] = useState("");
  const search = useRef(null);
  const heading = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    request(analysesUrl, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) {
        setRuns(data);
        setError("");
      }
    }).catch((failure) => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [revision]);

  const groups = new Map();
  for (const run of runs ?? []) {
    if (!groups.has(run.repository)) groups.set(run.repository, []);
    groups.get(run.repository).push(run);
  }
  const query = filters.repository.trim().toLowerCase();
  const filtered = Boolean(query || filters.status || filters.mode);
  const cards = [...groups].map(([repository, all]) => ({
    repository, all,
    visible: all.filter((run) => repository.toLowerCase().includes(query)
      && (!filters.status || filters.status === run.status) && (!filters.mode || filters.mode === run.mode)),
  })).filter(({ visible }) => visible.length);
  const change = (event) => setFilters({ ...filters, [event.target.name]: event.target.value });

  return (
    <section className="app-panel app-history" aria-labelledby="saved-runs-title">
      <div className="app-section-head"><h2 id="saved-runs-title" tabIndex={-1} ref={heading}>Your repositories</h2>
        <button type="button" className="button secondary" onClick={() => setRevision(revision + 1)}>Refresh</button>
      </div>
      <form className="app-form app-filters" role="search" aria-label="Filter analyses" onSubmit={(event) => event.preventDefault()}>
        <label>Search repositories<input ref={search} type="search" name="repository" placeholder="Owner or repository" value={filters.repository} onChange={change} /></label>
        <label>Status<select name="status" value={filters.status} onChange={change}><option value="">All statuses</option>{statuses.map((status) => <option key={status} value={status}>{label(status)}</option>)}</select></label>
        <label>Mode<select name="mode" value={filters.mode} onChange={change}><option value="">All modes</option>{modes.map((mode) => <option key={mode} value={mode}>{label(mode)}</option>)}</select></label>
      </form>
      {filtered && <div className="app-section-head"><p role="status">{cards.length ? `${cards.length} of ${groups.size} repositories` : "No saved runs match these filters."}</p><button type="button" className="button secondary" onClick={() => { setFilters(emptyFilters); search.current.focus(); }}>Clear filters</button></div>}
      <p role="status" className="app-list-message">{message || (!runs && !error ? "Loading analyses…" : runs?.length === 0 ? "Your saved repository cards will appear here." : "")}</p>
      {error && <p className="app-error" role="alert">{error}</p>}
      <ul className="app-cards">
        {cards.map(({ repository, all, visible }) => <li key={repository} className="app-card">
          <div className="app-section-head">
            <div><h3>{repoName(repository)}</h3><p>{visible.length === all.length ? all.length : `${visible.length} of ${all.length}`} saved {all.length === 1 ? "run" : "runs"}</p></div>
            <button type="button" className="button secondary app-remove" aria-label={`Delete saved repository ${repoName(repository)}`}
              onClick={() => setTarget({ repository, runs: all })}>Delete</button>
          </div>
          <ul>{visible.map((run) => <li key={run.id}>
            <Link className="app-run-link" href={resultPath(run.id)}>
              <span><strong>{label(run.mode)}</strong><small>{dateLabel(run.created_at)}</small></span>
              <Status value={run.status} />
              <span className="app-view-run">View run</span>
            </Link>
          </li>)}</ul>
        </li>)}
      </ul>
      {target && <DeleteRepository {...target} token={token} onClose={() => setTarget(null)} onDeleted={(ids) => {
        setRuns((current) => current.filter((run) => !ids.includes(run.id)));
        setMessage(`Removed ${repoName(target.repository)} from your saved repositories.`);
        setTarget(null);
        setRevision((value) => value + 1);
        requestAnimationFrame(() => heading.current?.focus());
      }} />}
    </section>
  );
}

export function WorkspaceClient() {
  const session = useWorkspaceSession();
  return (
    <>
      <div className="app-heading"><h1>Repository workspace<span>.</span></h1><p>Start an analysis or revisit the evidence behind a saved report.</p></div>
      {!session ? <p role="status">Loading workspace…</p> : session.error ? <p role="alert" className="app-error">The workspace could not connect to Django. Reload to try again.</p>
        : session.authenticated ? <><NewAnalysis token={session.csrfToken} /><SavedRuns token={session.csrfToken} /></>
          : <WorkspaceAccess />}
    </>
  );
}
