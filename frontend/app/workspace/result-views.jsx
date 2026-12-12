"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { dateLabel, label, request, resultPath, terminal } from "./api";

const readinessLabels = { observed: "Observed", not_observed: "Not observed in sample", unknown: "Coverage unavailable" };
const evidenceSections = ["repository", "files", "issues", "pull_requests", "branches", "commits", "ci_runs"];

function useResource(path) {
  const [state, setState] = useState({});
  useEffect(() => {
    const controller = new AbortController();
    request(path, { signal: controller.signal }).then((data) => {
      if (!controller.signal.aborted) setState({ path, data });
    }).catch((error) => {
      if (!controller.signal.aborted) setState({ path, error: error.message });
    });
    return () => controller.abort();
  }, [path]);
  return state.path === path ? state : {};
}

function ResultState({ error }) {
  return error ? <p className="app-error" role="alert">{error}</p> : <p role="status">Loading…</p>;
}

function Citations({ id, evidence }) {
  if (!evidence?.length) return null;
  return <ul className="app-citations">{evidence.map((entry) => <li key={entry.id}>
    <Link href={resultPath(id, "evidence", entry.id)} scroll={false}>{entry.id}</Link>
  </li>)}</ul>;
}

function GitHubLink({ url, children }) {
  return typeof url === "string" && url.startsWith("https://github.com/")
    ? <a className="app-text-link" href={url} target="_blank" rel="noreferrer">{children}</a>
    : null;
}

function Findings({ id, title, items, titleKey, detailKey }) {
  return (
    <section className="app-findings">
      <h2>{title}</h2>
      {items.length ? items.map((item, index) => (
        <article className="app-record" key={index}>
          <h3>{item[titleKey]}</h3><p>{item[detailKey]}</p><Citations id={id} evidence={item.evidence} />
        </article>
      )) : <p>No entries were recorded.</p>}
    </section>
  );
}

export function Report({ base, id }) {
  const { data, error } = useResource(`${base}report/`);
  if (!data) return <ResultState error={error} />;
  const metrics = [
    ["Overall health", data.score.score_out_of_100 === null ? "Unassessed" : `${data.score.score_out_of_100}/100`],
    ["Assessed points", `${data.score.earned_points}/${data.score.assessed_points}`],
    ["Recommendation source", data.recommendation_source
      ? [data.recommendation_source.platform, data.recommendation_source.framework].filter(Boolean).join(" via ")
      : label(data.source)],
  ];
  return (
    <>
      <div className="app-score-grid">{metrics.map(([title, value]) => <div key={title}><strong>{value}</strong><p>{title}</p></div>)}</div>
      <p className="app-score-note"><Link className="score-guide-link" href="/scoring">How scoring works</Link></p>
      <div className="app-exports" aria-label="Report formats">
        {[["json", "JSON"], ["md", "Markdown"], ["html", "HTML"], ["pdf", "PDF"]].map(([format, title]) =>
          <a key={format} className="button secondary" href={`${base}report/?output=${format}`}
            {...(format === "pdf" ? { download: "" } : { target: "_blank", rel: "noopener" })}>{title}</a>
        )}
      </div>
      <Findings id={id} title="Recommendations" items={data.recommendations} titleKey="action" detailKey="rationale" />
      <Findings id={id} title="Findings" items={data.findings} titleKey="title" detailKey="explanation" />
    </>
  );
}

export function Readiness({ base, id }) {
  const { data, error } = useResource(`${base}readiness/`);
  if (!data) return <ResultState error={error} />;
  return (
    <>
      <h2>Contribution readiness</h2>
      {data.archived && <p className="app-error">This repository is archived.</p>}
      {Object.entries(data.signals).map(([key, signal]) => <article className="app-record" key={key}>
        <h3>{signal.label}</h3><p>{readinessLabels[signal.status]}</p><Citations id={id} evidence={signal.evidence} />
      </article>)}
    </>
  );
}

function EditableChecklist({ data, base, id, token }) {
  const [items, setItems] = useState(data.items);
  const [pending, setPending] = useState({});
  const [errors, setErrors] = useState({});

  async function toggle(item, completed) {
    setPending((current) => ({ ...current, [item.id]: true }));
    setErrors((current) => ({ ...current, [item.id]: "" }));
    try {
      const result = await request(`${base}checklist/`, { method: "PUT", token, body: { item: item.id, completed } });
      setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, completed: result.completed } : entry));
    } catch (error) {
      setErrors((current) => ({ ...current, [item.id]: error.message }));
    } finally {
      setPending((current) => ({ ...current, [item.id]: false }));
    }
  }

  return (
    <>
      <h2>Contribution checklist</h2>
      <p role="status">{items.filter(({ completed }) => completed).length} of {items.length} complete</p>
      {data.archived && <p className="app-error">This repository is archived.</p>}
      {items.map((item) => <article className="app-record" key={item.id}>
        <label className="app-check"><input type="checkbox" checked={item.completed} disabled={pending[item.id]}
          onChange={(event) => toggle(item, event.target.checked)} /><strong>{item.title}</strong></label>
        <p>{item.description}</p><p className="app-meta">{readinessLabels[item.status]}</p>
        {item.evidence.length ? <Citations id={id} evidence={item.evidence} /> : <GitHubLink url={data.repository}>Check the repository on GitHub</GitHubLink>}
        {errors[item.id] && <p className="app-error" role="alert">{errors[item.id]}</p>}
      </article>)}
    </>
  );
}

export function Checklist({ base, id, token }) {
  const { data, error } = useResource(`${base}checklist/`);
  return data ? <EditableChecklist data={data} base={base} id={id} token={token} /> : <ResultState error={error} />;
}

function EvidenceRecord({ record, expanded }) {
  return (
    <details className="app-record" open={expanded}>
      <summary>{record.title || record.name || record.id}</summary>
      <dl>{Object.entries(record).filter(([key, value]) => key !== "url" && value !== null).map(([key, value]) =>
        <div key={key}><dt>{label(key)}</dt><dd>{typeof value === "object" ? JSON.stringify(value) : String(value)}</dd></div>
      )}</dl>
      <GitHubLink url={record.url}>Open on GitHub</GitHubLink>
    </details>
  );
}

export function Evidence({ base, evidence, openEvidence }) {
  const [section, setSection] = useState("repository");
  const lookup = useRef(null);
  const path = `${base}evidence/?${new URLSearchParams(evidence ? { id: evidence } : { section })}`;
  const { data, error } = useResource(path);
  const selectedSection = data?.section || section;
  function submit(event) {
    event.preventDefault();
    openEvidence(lookup.current.value.trim());
  }
  return (
    <>
      <h2>Evidence</h2>
      <form className="app-form app-evidence-form" onSubmit={submit}>
        <label>Section<select value={selectedSection} onChange={(event) => {
          setSection(event.target.value);
          lookup.current.value = "";
          if (evidence) openEvidence();
        }}>{evidenceSections.map((value) => <option value={value} key={value}>{label(value)}</option>)}</select></label>
        <label>Evidence ID<input key={evidence || ""} defaultValue={evidence || ""} ref={lookup} placeholder="issues:42" /></label>
        <button type="submit" className="button secondary">Find record</button>
      </form>
      {!data ? <ResultState error={error} /> : data.record ? <EvidenceRecord key={data.record.id} record={data.record} expanded /> :
        <>
          <p>{data.sections[section].coverage.available
            ? `${data.sections[section].records.length} saved records${data.sections[section].coverage.limit ? ` · sample limit ${data.sections[section].coverage.limit}` : ""}`
            : "Coverage unavailable for this section."}</p>
          {data.sections[section].records.map((record) => <EvidenceRecord record={record} key={record.id} />)}
        </>}
    </>
  );
}

export function Comparison({ base, job }) {
  const [baseline, setBaseline] = useState("");
  const { data: history, error: historyError } = useResource(`${base}history/?limit=100`);
  const { data, error } = useResource(`${base}diff/${baseline ? `?${new URLSearchParams({ base: baseline })}` : ""}`);
  return (
    <>
      <h2>Compare snapshots</h2>
      {historyError && <p className="app-error" role="alert">{historyError}</p>}
      <label className="app-single-field">Compare with earlier analysis
        <select value={baseline} onChange={(event) => setBaseline(event.target.value)}>
          <option value="">Nearest earlier snapshot</option>
          {(history?.results || []).filter((run) => terminal.has(run.status)
            && (run.created_at < job.created_at || (run.created_at === job.created_at && run.id < job.id)))
            .map((run) => <option key={run.id} value={run.id}>{dateLabel(run.created_at)} · {label(run.mode)}</option>)}
        </select>
      </label>
      {!data ? <ResultState error={error} /> : <>
        <p>Baseline sampled {dateLabel(data.base.as_of)} · {label(data.base.mode)}</p>
        {Object.entries(data.sections).map(([key, section]) => <details className="app-record" key={key}>
          <summary>{label(key)} · {section.comparable ? `${section.entered_sample.length} entered, ${section.left_sample.length} left, ${section.changed.length} changed` : "coverage unavailable"}</summary>
          {section.comparable && <ul>
            {section.entered_sample.map((id) => <li key={`new-${id}`}>Entered sample · {id}</li>)}
            {section.left_sample.map((id) => <li key={`old-${id}`}>Left sample · {id}</li>)}
            {section.changed.map((entry) => <li key={entry.id}>{entry.id} · {entry.fields.map(label).join(", ")}</li>)}
          </ul>}
        </details>)}
      </>}
    </>
  );
}

export function Trends({ base, id }) {
  const { data, error } = useResource(`${base}trends/`);
  if (!data) return <ResultState error={error} />;
  return (
    <>
      <h2>Repository trends</h2>
      {data.points.length ? <>
        <p>Score changes use comparable runs with the same mode, scoring version, and assessed categories.</p>
        <div className="app-table-scroll" role="region" aria-label="Repository trend samples" tabIndex={0}>
          <table className="app-trends">
            <thead><tr>{["Sample", "Overall score", "Assessed", "Change", "Readiness"].map((heading) => <th scope="col" key={heading}>{heading}</th>)}</tr></thead>
            <tbody>{data.points.map((point) => <tr key={point.id}>
              <td><Link href={resultPath(point.id, "trends")} aria-current={point.id === id ? "page" : undefined}>{dateLabel(point.as_of)}</Link><p>{label(point.mode)} · {label(point.status)}</p></td>
              <td>{point.score === null ? "Coverage gap" : <>{point.score}/100<meter value={point.score} min={0} max={100} aria-label="Overall health score" /></>}</td>
              <td>{point.assessed_points === null ? "Unavailable" : `${point.earned_points}/${point.assessed_points}`}</td>
              <td>{point.score_delta === null ? "—" : `${point.score_delta > 0 ? "+" : ""}${point.score_delta}`}</td>
              <td><details><summary>{Object.values(point.readiness).filter((value) => value === "observed").length} observed</summary>
                <ul>{Object.entries(point.readiness).map(([key, value]) => <li key={key}>{label(key)} · {readinessLabels[value]}</li>)}</ul>
              </details></td>
            </tr>)}</tbody>
          </table>
        </div>
      </> : <p>Trends will appear after this repository has a scored run.</p>}
    </>
  );
}
