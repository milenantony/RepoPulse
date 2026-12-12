"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";

function pretty(value) {
  return value.replaceAll("_", " ");
}

function GuestReport({ report, status }) {
  return (
    <article className="guest-report">
      <div className="guest-report-head">
        <div><p className="kicker"><span />Guest report</p><h2>{report.repository.replace("https://github.com/", "")}</h2></div>
        <p className="guest-score">{report.score.score_out_of_100 ?? "Unassessed"}{report.score.score_out_of_100 !== null && <small> / 100</small>}</p>
      </div>
      <p>{status === "partial" ? "Partial analysis" : "Analysis complete"} · {report.score.earned_points}/{report.score.assessed_points} assessed points · {[report.recommendation_source?.platform, report.recommendation_source?.framework].filter(Boolean).join(" via ") || pretty(report.source)}</p>
      <p><Link className="score-guide-link" href="/scoring" target="_blank" rel="noopener">How scoring works (opens in a new tab)</Link></p>
      <div className="guest-report-grid">
        <section><h3>Recommendations</h3>{report.recommendations.map((item, index) => <GuestFinding key={index} entry={item} title={item.action} detail={item.rationale} />)}</section>
        <div>
          <section><h3>Coverage</h3><ul>{Object.entries(report.coverage).map(([key, sample]) => <li key={key}>{pretty(key)} <span>{sample.available ? `${sample.inspected ?? "Available"}${sample.inspected === undefined ? "" : " inspected"}` : "Unavailable"}</span></li>)}</ul></section>
          <section><h3>Contribution readiness</h3><ul>{Object.entries(report.contribution_readiness?.signals || {}).map(([key, signal]) => <li key={key}>{signal.label} <span>{pretty(signal.status)}</span></li>)}</ul></section>
        </div>
      </div>
      {report.findings.length > 0 && <section><h3>Specialist findings</h3>{report.findings.map((item, index) => <GuestFinding key={index} entry={item} title={item.title} detail={item.explanation} />)}</section>}
    </article>
  );
}

function GuestFinding({ entry, title, detail }) {
  return (
    <div className="guest-finding">
      <h4>{title}</h4><p>{detail}</p>
      <div className="guest-citations">{entry.evidence.filter(({ url }) => url.startsWith("https://github.com/")).map(({ id, url }) =>
        <a key={id} href={url} target="_blank" rel="noreferrer">{id}</a>
      )}</div>
    </div>
  );
}

export function GuestWorkspace() {
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const request = useRef(null);

  useEffect(() => {
    const clear = () => {
      request.current?.abort();
      request.current = null;
      setBusy(false);
      setStage(null);
      setResult(null);
      setError("");
    };
    const clearRestoredPage = (event) => { if (event.persisted) clear(); };
    window.addEventListener("pagehide", clear);
    window.addEventListener("pageshow", clearRestoredPage);
    return () => {
      request.current?.abort();
      window.removeEventListener("pagehide", clear);
      window.removeEventListener("pageshow", clearRestoredPage);
    };
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (request.current) return;
    const fields = new FormData(event.currentTarget);
    const controller = new AbortController();
    request.current = controller;
    setResult(null);
    setError("");
    setStage({ stage: "starting", progress: 0 });
    setBusy(true);
    try {
      const path = "/api/guest-analysis/";
      const status = await fetch(path, { cache: "no-store", signal: controller.signal });
      if (!status.ok) throw new Error("Guest analysis is temporarily unavailable.");
      const { csrfToken } = await status.json();
      const response = await fetch(path, {
        cache: "no-store", method: "POST", signal: controller.signal,
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({ repository_url: fields.get("repository_url").trim(), mode: fields.get("mode") }),
      });
      if (!response.ok) {
        const errorBody = await response.json().catch(() => ({}));
        throw new Error(errorBody.detail || errorBody.repository_url?.[0] || "The analysis could not start.");
      }
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let pending = "";
      let finished = false;
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          if (request.current !== controller) break;
          pending += value;
          const lines = pending.split("\n");
          pending = lines.pop();
          for (const line of lines.filter(Boolean)) {
            const update = JSON.parse(line);
            if (update.type === "progress") setStage(update);
            if (update.type === "result") {
              finished = true;
              if (update.report?.score) setResult(update);
              setError(update.error || "");
            }
          }
        }
      } finally {
        reader.releaseLock();
      }
      if (!finished) throw new Error("The connection ended before the report was ready. Try a new run.");
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure.message);
    } finally {
      if (request.current === controller) {
        request.current = null;
        setStage(null);
        setBusy(false);
      }
    }
  }

  return (
    <>
      <div className="guest-heading">
        <h1>Analyze as a guest<span>.</span></h1>
        <p>Keep this page open while RepoPulse runs. Refreshing or leaving clears your guest results.</p>
      </div>
      <form className="guest-form" onSubmit={submit}>
        <label>Repository URL <input name="repository_url" type="url" placeholder="https://github.com/owner/repository" maxLength={200} required /></label>
        <label>Analysis mode <select name="mode" defaultValue="quick"><option value="quick">Quick</option><option value="standard">Standard</option></select></label>
        <button className="button primary" disabled={busy}>{busy ? "Analyzing…" : "Run analysis"}</button>
      </form>
      {stage && <div className="guest-progress"><label htmlFor="guest-progress" role="status">{pretty(stage.stage)} · {stage.progress}%</label><progress id="guest-progress" value={stage.progress} max={100} /></div>}
      {error && <p className="guest-error" role="alert">{error}</p>}
      {result && <GuestReport report={result.report} status={result.status} />}
    </>
  );
}
