const element = (id) => document.getElementById(id);
const statusLabel = (value) => (value || "unknown").replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase());
const repoName = (url) => url.replace(/^https:\/\/github\.com\//i, "");
const dateLabel = (date) => new Date(date).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
const terminal = new Set(["completed", "partial"]);
const active = new Set(["queued", "running"]);
const csrf = document.querySelector(".account [name=csrfmiddlewaretoken]").value;
const analysesUrl = "/api/analyses/";
const resultId = element("main").dataset.analysisId;
const resultsPath = (id) => `/workspace/results/${id}/`;
const filters = element("analysis-filters");
const deleteDialog = element("delete-repository");
const detail = element("detail-content");
const views = document.querySelectorAll("[data-view]");
const viewNames = new Set([...views].map((button) => button.dataset.view));
let jobs = [];
let selected = null;
let selectedStatus = null;
let selectionVersion = 0;
let viewVersion = 0;
let currentView = "report";
let currentEvidence;
let poll;
let pendingDelete;
let deleting = false;

function node(tag, content, className) {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = content;
  if (className) item.className = className;
  return item;
}

function showMessage(id, content) {
  const item = element(id);
  item.textContent = content;
  item.hidden = !content;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { Accept: "application/json", ...(options.method && {
      "Content-Type": "application/json", "X-CSRFToken": csrf,
    }) },
    credentials: "same-origin",
    cache: "no-store",
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = [data.detail, ...Object.values(data).flat()].find((value) => typeof value === "string");
    const error = new Error(
      [401, 403].includes(response.status) ? "Your session may have expired. Reload the page to sign in again."
        : message || `Request failed (HTTP ${response.status}).`,
    );
    error.status = response.status;
    throw error;
  }
  return data;
}

function setStatus(item, value) {
  item.textContent = statusLabel(value);
  item.dataset.status = value;
}

function renderList() {
  const list = element("analysis-list");
  const focusedLink = list.contains(document.activeElement) ? document.activeElement.getAttribute("href") : null;
  const { repository, status, mode } = filters.elements;
  const query = repository.value.trim().toLowerCase();
  const filtering = Boolean(query || status.value || mode.value);
  const matches = jobs.filter((job) =>
    job.repository.toLowerCase().includes(query)
    && (!status.value || job.status === status.value)
    && (!mode.value || job.mode === mode.value)
  );
  showMessage("filter-summary", filtering && jobs.length
    ? (matches.length ? `${matches.length} of ${jobs.length} analyses` : "No analyses match these filters.")
    : "");
  element("filter-footer").hidden = !filtering;
  const repositories = new Map();
  for (const job of matches) {
    if (!repositories.has(job.repository)) repositories.set(job.repository, []);
    repositories.get(job.repository).push(job);
  }
  list.replaceChildren(...Array.from(repositories, ([repository, runs]) => {
    const row = node("li");
    const allRuns = jobs.filter((job) => job.repository === repository);
    const heading = node("div", undefined, "repository-card-heading");
    const title = node("div");
    title.append(node("h3", repoName(repository)), node("p", `${allRuns.length} saved ${allRuns.length === 1 ? "run" : "runs"}`, "metadata"));
    const remove = node("button", "Delete", "delete-repo-button");
    remove.type = "button";
    remove.setAttribute("aria-label", `Delete saved repository ${repoName(repository)}`);
    remove.addEventListener("click", () => openRemoveDialog(repository, allRuns));
    heading.append(title, remove);

    const runList = node("ul", undefined, "repository-runs");
    for (const job of runs) {
      const run = node("li");
      const link = node("a");
      link.href = resultsPath(job.id);
      const meta = node("span");
      meta.append(node("strong", statusLabel(job.mode)), node("span", dateLabel(job.created_at), "metadata"));
      const status = node("span", undefined, "status");
      setStatus(status, job.status);
      link.append(meta, status, node("span", "View run", "view-run"));
      run.append(link);
      runList.append(run);
    }
    row.append(heading, runList);
    return row;
  }));
  if (focusedLink) [...list.querySelectorAll("a")].find((item) => item.getAttribute("href") === focusedLink)?.focus();
}

function openRemoveDialog(repository, runs) {
  pendingDelete = { repository_url: repository, analysis_ids: runs.map((job) => job.id) };
  const hasActive = runs.some((job) => active.has(job.status));
  element("delete-description").textContent =
    `${repoName(repository)} has ${runs.length} saved ${runs.length === 1 ? "run" : "runs"}. Deleting it removes those runs, reports, and checklist progress from RepoPulse.`;
  element("confirm-delete").disabled = hasActive;
  showMessage("delete-error", hasActive ? "Wait for the active runs to finish before deleting this repository." : "");
  deleteDialog.showModal();
}

async function loadJobs() {
  try {
    jobs = await api(analysesUrl);
    renderList();
    showMessage("list-message", jobs.length ? "" : "Your analyses will appear here after you run one.");
  } catch (error) {
    showMessage("list-message", error.message);
  }
}

function bookmarkUrl() {
  const url = new URL(resultsPath(selected.id), location.origin);
  if (currentView !== "report") url.searchParams.set("view", currentView);
  if (currentView === "evidence" && currentEvidence) url.searchParams.set("evidence", currentEvidence);
  return url;
}

function updateLocation(navigation) {
  if (!navigation) return;
  const url = bookmarkUrl();
  url.hash = location.hash;
  if (url.href !== location.href) window.history[navigation + "State"](null, "", url);
  element("bookmark-url").hidden = true;
  showMessage("bookmark-message", "");
}

function restoreLocation() {
  if (!selected) return;
  const params = new URLSearchParams(location.search);
  const requestedView = params.get("view");
  const view = viewNames.has(requestedView) ? requestedView : "report";
  const evidenceId = view === "evidence" ? params.get("evidence") : null;
  if (selectedStatus === null) selectJob(selected, { view, evidenceId });
  else if (terminal.has(selectedStatus)) showView(view, evidenceId, null);
  else {
    currentView = view;
    currentEvidence = evidenceId;
  }
}

function selectJob(job, { view = "report", evidenceId = null } = {}) {
  clearTimeout(poll);
  selectionVersion += 1;
  viewVersion += 1;
  selected = job;
  selectedStatus = null;
  currentView = view;
  currentEvidence = evidenceId;
  element("bookmark-url").hidden = true;
  showMessage("bookmark-message", "");
  element("selection").hidden = false;
  element("result-area").hidden = true;
  element("retry").hidden = true;
  element("job-progress").value = 0;
  element("job-percent").textContent = "";
  element("job-stage").textContent = "Loading progress…";
  element("job-title").textContent = repoName(job.repository);
  element("job-mode").textContent = `${statusLabel(job.mode)} analysis`;
  element("job-date").textContent = dateLabel(job.created_at);
  setStatus(element("job-status"), job.status);
  showMessage("job-error", "");
  showMessage("detail-message", "");
  updateStatus(selectionVersion);
}

async function updateStatus(version) {
  clearTimeout(poll);
  try {
    const status = await api(`${analysesUrl}${selected.id}/status/`);
    if (version !== selectionVersion) return;
    const previous = selectedStatus;
    selectedStatus = status.status;
    selected.status = selectedStatus;
    setStatus(element("job-status"), selectedStatus);
    element("job-stage").textContent = statusLabel(status.stage);
    element("job-percent").textContent = `${status.progress}%`;
    element("job-progress").value = status.progress;
    showMessage("job-error", status.error);
    showMessage("detail-message", "");
    element("retry").hidden = !["pending", "partial", "failed"].includes(selectedStatus);
    element("result-area").hidden = !terminal.has(selectedStatus);
    if (terminal.has(selectedStatus) && selectedStatus !== previous) showView(currentView, currentEvidence, null);
    if (active.has(selectedStatus)) poll = setTimeout(() => updateStatus(version), 2500);
  } catch (error) {
    if (version !== selectionVersion) return;
    showMessage("detail-message", error.message);
    if (![401, 403, 404].includes(error.status)) poll = setTimeout(() => updateStatus(version), 5000);
  }
}

function safeGitHubLink(url, label) {
  if (typeof url !== "string" || !/^https:\/\/github\.com\//i.test(url)) return node("span", label);
  const link = node("a", label);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function evidenceLinks(links = []) {
  const list = node("div", undefined, "references");
  for (const link of links) {
    const inspect = node("button", link.id);
    inspect.type = "button";
    inspect.addEventListener("click", () => showView("evidence", link.id));
    list.append(inspect);
  }
  return list;
}

function renderReport(report, base) {
  const metrics = node("div", undefined, "metrics");
  for (const [label, value] of [
    ["Overall health", report.score.score_out_of_100 === null ? "Unassessed" : `${report.score.score_out_of_100}/100`],
    ["Assessed points", `${report.score.earned_points}/${report.score.assessed_points}`],
    ["Report source", statusLabel(report.source)],
  ]) {
    const metric = node("div", undefined, "metric");
    metric.append(node("strong", value), node("span", label, "metadata"));
    metrics.append(metric);
  }
  const downloads = node("div", undefined, "downloads");
  for (const [format, label] of [["json", "JSON"], ["md", "Markdown"], ["html", "HTML"], ["pdf", "PDF"]]) {
    const link = node("a", label, "download");
    link.href = `${base}report/?output=${format}`;
    if (format === "pdf") link.download = "";
    else {
      link.target = "_blank";
      link.rel = "noopener";
    }
    downloads.append(link);
  }
  detail.append(metrics, downloads);
  for (const [heading, entries, title, description] of [
    ["Recommendations", report.recommendations, "action", "rationale"],
    ["Findings", report.findings, "title", "explanation"],
  ]) {
    detail.append(node("h3", heading, "detail-content-heading"));
    if (!entries.length) detail.append(node("p", "No entries were recorded.", "empty"));
    for (const item of entries) {
      const record = node("article", undefined, "record");
      record.append(node("strong", item[title]), node("p", item[description]));
      if (item.evidence.length) record.append(evidenceLinks(item.evidence));
      detail.append(record);
    }
  }
}

function renderReadiness(readiness) {
  if (readiness.archived) detail.append(node("p", "This repository is archived.", "message"));
  for (const signal of Object.values(readiness.signals)) {
    const record = node("div", undefined, "record");
    const labels = { observed: "Observed", not_observed: "Not observed in sample", unknown: "Coverage unavailable" };
    record.append(node("strong", signal.label), node("p", labels[signal.status]));
    if (signal.evidence.length) record.append(evidenceLinks(signal.evidence));
    detail.append(record);
  }
}

function renderChecklist(checklist, base, version) {
  const progress = node("p", "", "metadata");
  const count = () => {
    const completed = checklist.items.filter((item) => item.completed).length;
    progress.textContent = `${completed} of ${checklist.items.length} complete`;
  };
  count();
  detail.append(node("h3", "Contribution checklist"), progress);
  if (checklist.archived) detail.append(node("p", "This repository is archived.", "message"));
  const messages = {
    observed: "Evidence found in the sample.",
    not_observed: "No matching evidence was observed in the sample.",
    unknown: "Evidence coverage is unavailable.",
  };
  for (const item of checklist.items) {
    const row = node("article", undefined, "record");
    const label = node("label", undefined, "checklist-toggle");
    const checkbox = node("input");
    checkbox.type = "checkbox";
    checkbox.checked = item.completed;
    label.append(checkbox, node("strong", item.title));
    const feedback = node("p", "", "message");
    feedback.setAttribute("role", "status");
    feedback.hidden = true;
    checkbox.addEventListener("change", async () => {
      checkbox.disabled = true;
      feedback.hidden = true;
      try {
        const result = await api(`${base}checklist/`, {
          method: "PUT", body: JSON.stringify({ item: item.id, completed: checkbox.checked }),
        });
        item.completed = result.completed;
        count();
      } catch (error) {
        checkbox.checked = item.completed;
        feedback.textContent = error.message;
        feedback.hidden = false;
      } finally {
        checkbox.disabled = false;
        if (version === viewVersion && document.activeElement === document.body) checkbox.focus();
      }
    });
    row.append(label, node("p", item.description), node("p", messages[item.status], "metadata"));
    if (item.evidence.length) row.append(evidenceLinks(item.evidence));
    else row.append(safeGitHubLink(checklist.repository, "Check the repository on GitHub"));
    row.append(feedback);
    detail.append(row);
  }
}

function renderTrends(trends) {
  detail.append(node("h3", "Repository trends"));
  if (!trends.points.length) {
    detail.append(node("p", "Trends will appear after this repository has a scored run."));
    return;
  }
  detail.append(node("p", "Score changes require consecutive runs with the same mode, scoring version, and assessed categories.", "metadata"));
  const scroll = node("div", undefined, "trend-scroll");
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", "Repository trend samples");
  const table = node("table", undefined, "trend-table");
  const heading = node("tr");
  for (const label of ["Sample", "Overall score", "Assessed", "Change", "Readiness"]) {
    const cell = node("th", label);
    cell.scope = "col";
    heading.append(cell);
  }
  table.createTHead().append(heading);
  const body = table.createTBody();
  for (const point of trends.points) {
    const row = body.insertRow();
    const sample = row.insertCell();
    const link = node("a", dateLabel(point.as_of));
    link.href = `${resultsPath(point.id)}?${new URLSearchParams({ view: "trends" })}`;
    if (point.id === selected.id) link.setAttribute("aria-current", "true");
    sample.append(link, node("p", `${statusLabel(point.mode)} · ${statusLabel(point.status)}`, "metadata"));
    const score = row.insertCell();
    if (point.score === null) score.textContent = "Coverage gap";
    else {
      const meter = node("meter");
      meter.min = 0;
      meter.max = 100;
      meter.value = point.score;
      meter.setAttribute("aria-label", "Overall health score");
      score.append(node("span", `${point.score}/100`), meter);
    }
    row.insertCell().textContent = point.assessed_points === null
      ? "Unavailable" : `${point.earned_points}/${point.assessed_points}`;
    row.insertCell().textContent = point.score_delta === null
      ? "—" : `${point.score_delta > 0 ? "+" : ""}${point.score_delta}`;
    const readiness = node("details");
    const statuses = Object.values(point.readiness);
    const observed = statuses.filter((status) => status === "observed").length;
    const unknown = statuses.filter((status) => status === "unknown").length;
    readiness.append(node("summary", `${observed} observed${unknown ? `, ${unknown} unknown` : ""}`));
    const signals = node("ul");
    for (const [key, value] of Object.entries(point.readiness)) {
      signals.append(node("li", `${statusLabel(key)} · ${statusLabel(value)}`));
    }
    readiness.append(signals);
    row.insertCell().append(readiness);
  }
  scroll.append(table);
  detail.append(scroll);
}

function renderEvidenceRecord(record, expanded = false) {
  const item = node("details");
  item.open = expanded;
  item.append(node("summary", record.title || record.name || record.id));
  const fields = node("dl");
  for (const [key, value] of Object.entries(record)) {
    if (value === null || key === "url") continue;
    const description = typeof value === "object" ? JSON.stringify(value) : String(value);
    fields.append(node("dt", statusLabel(key)), node("dd", description));
  }
  item.append(fields);
  if (record.url) item.append(safeGitHubLink(record.url, "Open on GitHub"));
  return item;
}

async function renderEvidence(base, version, evidenceId) {
  const sections = ["repository", "files", "issues", "pull_requests", "branches", "commits", "ci_runs"];
  const form = node("form", undefined, "evidence-controls");
  const group = node("label", "Section");
  const select = node("select");
  for (const section of sections) {
    const option = node("option", statusLabel(section));
    option.value = section;
    select.append(option);
  }
  group.append(select);
  const lookup = node("label", "Evidence ID");
  const input = node("input");
  input.placeholder = "issues:42";
  input.value = evidenceId || "";
  lookup.append(input);
  const submit = node("button", "Find record");
  submit.type = "submit";
  form.append(group, lookup, submit);
  const result = node("div");
  detail.append(form, result);
  let request = 0;
  async function load(id) {
    const sequence = ++request;
    const query = new URLSearchParams(id ? { id } : { section: select.value });
    result.replaceChildren(node("p", "Loading evidence…"));
    try {
      const evidence = await api(`${base}evidence/?${query}`);
      if (version !== viewVersion || sequence !== request) return;
      if (id) {
        select.value = evidence.section;
        if (id !== currentEvidence) {
          currentEvidence = id;
          updateLocation("push");
        }
        result.replaceChildren(renderEvidenceRecord(evidence.record, true));
      } else {
        if (currentEvidence) {
          currentEvidence = null;
          updateLocation("push");
        }
        const section = evidence.sections[select.value];
        const summary = section.coverage.available
          ? `${section.records.length} saved records${section.coverage.limit ? ` · sample limit ${section.coverage.limit}` : ""}`
          : "Coverage unavailable for this section.";
        result.replaceChildren(node("p", summary, "metadata"), ...section.records.map((record) => renderEvidenceRecord(record)));
      }
    } catch (error) {
      if (sequence === request) result.replaceChildren(node("p", error.message, "message"));
    }
  }
  form.addEventListener("submit", (event) => { event.preventDefault(); load(input.value.trim()); });
  select.addEventListener("change", () => { input.value = ""; load(); });
  await load(evidenceId);
}

async function renderComparison(base, version, job) {
  const history = await api(`${base}history/?limit=100`);
  if (version !== viewVersion) return;
  const label = node("label", "Compare with earlier analysis");
  const select = node("select");
  const nearest = node("option", "Nearest earlier snapshot");
  nearest.value = "";
  select.append(nearest);
  for (const entry of history.results.filter((item) =>
    terminal.has(item.status) && (item.created_at < job.created_at || item.created_at === job.created_at && item.id < job.id)
  )) {
    const option = node("option", `${dateLabel(entry.created_at)} · ${statusLabel(entry.mode)}`);
    option.value = entry.id;
    select.append(option);
  }
  label.append(select);
  const result = node("div");
  detail.append(label, result);
  let request = 0;
  async function compare() {
    const sequence = ++request;
    result.replaceChildren(node("p", "Loading comparison…"));
    try {
      const query = select.value ? `?${new URLSearchParams({ base: select.value })}` : "";
      const diff = await api(`${base}diff/${query}`);
      if (version !== viewVersion || sequence !== request) return;
      result.replaceChildren(node("p", `Baseline sampled ${dateLabel(diff.base.as_of)} · ${statusLabel(diff.base.mode)}`, "metadata"));
      for (const [name, section] of Object.entries(diff.sections)) {
        const item = node("details");
        if (!section.comparable) item.append(node("summary", `${statusLabel(name)} · coverage unavailable`));
        else {
          item.append(node("summary", `${statusLabel(name)} · ${section.entered_sample.length} entered, ${section.left_sample.length} left, ${section.changed.length} changed`));
          const changes = node("ul");
          for (const id of section.entered_sample) changes.append(node("li", `Entered sample · ${id}`));
          for (const id of section.left_sample) changes.append(node("li", `Left sample · ${id}`));
          for (const row of section.changed) changes.append(node("li", `${row.id} · ${row.fields.map(statusLabel).join(", ")}`));
          if (changes.childElementCount) item.append(changes);
        }
        result.append(item);
      }
    } catch (error) {
      if (sequence === request) result.replaceChildren(node("p", error.message, "message"));
    }
  }
  select.addEventListener("change", compare);
  await compare();
}

async function showView(view, evidenceId = null, navigation = "push") {
  const version = ++viewVersion;
  currentView = view;
  currentEvidence = evidenceId;
  updateLocation(navigation);
  for (const button of views) button.setAttribute("aria-pressed", String(button.dataset.view === view));
  const job = selected;
  const base = `${analysesUrl}${job.id}/`;
  detail.replaceChildren(node("p", "Loading…"));
  try {
    if (view === "evidence" || view === "history") {
      detail.replaceChildren();
      if (view === "evidence") await renderEvidence(base, version, evidenceId);
      else await renderComparison(base, version, job);
      return;
    }
    const result = await api(`${base}${view}/`);
    if (version !== viewVersion) return;
    detail.replaceChildren();
    if (view === "report") renderReport(result, base);
    else if (view === "readiness") renderReadiness(result);
    else if (view === "checklist") renderChecklist(result, base, version);
    else if (view === "trends") renderTrends(result);
  } catch (error) {
    if (version === viewVersion) detail.replaceChildren(node("p", error.message, "message"));
  }
}

for (const button of views) button.addEventListener("click", () => showView(button.dataset.view));
window.addEventListener("popstate", restoreLocation);
element("copy-bookmark")?.addEventListener("click", async () => {
  const url = bookmarkUrl().href;
  try {
    await navigator.clipboard.writeText(url);
    if (selected && bookmarkUrl().href === url) showMessage("bookmark-message", "Link copied.");
  } catch {
    if (!selected || bookmarkUrl().href !== url) return;
    const input = element("bookmark-url");
    input.value = url;
    input.hidden = false;
    input.select();
    showMessage("bookmark-message", "Select and copy this link.");
  }
});
filters?.elements.repository.addEventListener("input", renderList);
filters?.elements.status.addEventListener("change", renderList);
filters?.elements.mode.addEventListener("change", renderList);
filters?.addEventListener("submit", (event) => event.preventDefault());
filters?.addEventListener("reset", (event) => {
  event.preventDefault();
  const { repository, status, mode } = filters.elements;
  repository.value = "";
  status.value = "";
  mode.value = "";
  renderList();
  filters.elements.repository.focus();
});
element("refresh")?.addEventListener("click", loadJobs);
deleteDialog?.addEventListener("cancel", (event) => {
  if (deleting) event.preventDefault();
});
element("confirm-delete")?.addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const cancel = deleteDialog.querySelector("form button");
  deleting = true;
  button.disabled = true;
  cancel.disabled = true;
  try {
    await api(`${analysesUrl}repository/`, { method: "DELETE", body: JSON.stringify(pendingDelete) });
    deleteDialog.close();
    await loadJobs();
  } catch (error) {
    showMessage("delete-error", error.message);
  } finally {
    deleting = false;
    button.disabled = false;
    cancel.disabled = false;
  }
});
element("analysis-form")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submit = form.querySelector("button");
  const fields = new FormData(form);
  submit.disabled = true;
  showMessage("form-message", "");
  try {
    const job = await api(analysesUrl, {
      method: "POST",
      body: JSON.stringify({ repository_url: fields.get("repository_url").trim(), mode: fields.get("mode") }),
    });
    window.location.assign(resultsPath(job.id));
  } catch (error) {
    showMessage("form-message", error.message);
  } finally {
    submit.disabled = false;
  }
});

element("retry")?.addEventListener("click", async (event) => {
  const button = event.currentTarget;
  const job = selected;
  button.disabled = true;
  try {
    const queued = await api(`${analysesUrl}${job.id}/retry/`, { method: "POST" });
    if (selected?.id === job.id) selectJob(queued, { view: currentView, evidenceId: currentEvidence });
  } catch (error) {
    if (selected?.id === job.id) showMessage("detail-message", error.message);
  } finally {
    button.disabled = false;
  }
});

if (resultId) {
  api(`${analysesUrl}${resultId}/`).then((job) => {
    selected = job;
    restoreLocation();
  }).catch((error) => showMessage("detail-message", error.message));
} else {
  const params = new URLSearchParams(location.search);
  const legacyId = params.get("analysis");
  if (legacyId && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(legacyId)) {
    params.delete("analysis");
    const query = params.toString();
    window.location.replace(resultsPath(legacyId.toLowerCase()) + (query ? `?${query}` : ""));
  } else {
    loadJobs();
  }
}
