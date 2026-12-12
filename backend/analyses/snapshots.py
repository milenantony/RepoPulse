FILE_SIGNALS = {
    "readme": ("README", "readme"),
    "contributing_guide": ("Contribution guide", "contributing"),
    "code_of_conduct": ("Code of conduct", "code_of_conduct"),
    "license_file": ("License file", "license"),
}
EVIDENCE_SECTIONS = ("files", "issues", "pull_requests", "branches", "commits", "ci_runs")
DIFF_SECTIONS = ("repository", *EVIDENCE_SECTIONS)


def section_available(snapshot, section):
    if section == "repository":
        return bool(snapshot.get("repository"))
    return snapshot.get("coverage", {}).get(section, {}).get("available", False)


def evidence_rows(snapshot, section):
    if section == "repository":
        record = snapshot.get("repository")
        return [record] if record else []
    return snapshot.get(section, [])


def contribution_readiness(snapshot):
    files = evidence_rows(snapshot, "files")
    signals = {}
    for key, (label, prefix) in FILE_SIGNALS.items():
        matches = [
            row["id"] for row in files if row.get("type") in {None, "file"}
            and row["name"].lower().split(".", 1)[0].replace("-", "_") == prefix
        ]
        signals[key] = readiness_signal(label, matches, section_available(snapshot, "files"))

    starter_issues = [
        row["id"] for row in evidence_rows(snapshot, "issues")
        if str(row.get("state")).lower() == "open"
        and any(
            str(label).strip().casefold() in {"good first issue", "help wanted"}
            for label in (row.get("labels") or [])
        )
    ]
    signals["starter_issues"] = readiness_signal(
        "Open issues labeled good first issue or help wanted",
        starter_issues, section_available(snapshot, "issues"),
    )
    return {
        "version": 1,
        "as_of": snapshot.get("collected_at"),
        "archived": snapshot.get("repository", {}).get("archived"),
        "signals": signals,
    }


def readiness_signal(label, matches, available):
    status = "unknown"
    if available:
        status = "observed" if matches else "not_observed"
    return {"label": label, "status": status, "evidence_ids": matches if available else []}


def compare_snapshots(before, after):
    sections = {}
    for section in DIFF_SECTIONS:
        if not all(section_available(snapshot, section) for snapshot in (before, after)):
            sections[section] = {"comparable": False}
            continue
        old, new = (
            {row["id"]: row for row in evidence_rows(snapshot, section)}
            for snapshot in (before, after)
        )
        sections[section] = {
            "comparable": True,
            "entered_sample": sorted(new.keys() - old.keys()),
            "left_sample": sorted(old.keys() - new.keys()),
            "changed": [
                {
                    "id": key,
                    "fields": sorted(
                        field for field in old[key].keys() | new[key].keys()
                        if field not in old[key] or field not in new[key] or old[key][field] != new[key][field]
                    ),
                }
                for key in sorted(old.keys() & new.keys()) if old[key] != new[key]
            ],
        }
    return sections


def trend_points(jobs):
    points = []
    previous_basis = None
    for job in jobs:
        metrics = job.metrics
        assessed_categories = {
            key: entry["maximum"] for key, entry in metrics.get("categories", {}).items()
            if entry.get("score") is not None
        }
        overall = metrics.get("score_out_of_100")
        basis = (
            (job.mode, metrics["scoring_version"], assessed_categories)
            if overall is not None and assessed_categories and metrics.get("scoring_version") is not None else None
        )
        readiness = contribution_readiness(job.snapshot)
        points.append({
            "id": job.pk,
            "as_of": metrics.get("as_of") or job.created_at,
            "mode": job.mode,
            "status": job.status,
            "score": overall,
            "earned_points": metrics.get("earned_points"),
            "assessed_points": metrics.get("assessed_points"),
            "scoring_version": metrics.get("scoring_version"),
            "score_delta": overall - points[-1]["score"] if basis and basis == previous_basis else None,
            "readiness": {
                key: signal["status"] for key, signal in readiness["signals"].items()
            },
        })
        previous_basis = basis
    return points
