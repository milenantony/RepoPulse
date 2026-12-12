from datetime import timedelta
from statistics import mean

from django.utils.dateparse import parse_datetime


def age_days(value, now):
    date = parse_datetime(value) if isinstance(value, str) else None
    return max(0, (now - date).days) if date and date.tzinfo else None


def calculate_metrics(snapshot):
    now = parse_datetime(snapshot["collected_at"])
    coverage = snapshot["coverage"]
    categories = {}
    metrics = {}

    def available(section):
        return coverage.get(section, {}).get("available", False)

    def category(name, maximum, score):
        categories[name] = {"score": score, "maximum": maximum}

    files = {row["name"].lower() for row in snapshot.get("files", [])}
    category("documentation", 20, (
        10 * any(name.startswith("readme") for name in files)
        + 5 * ("docs" in files)
        + 5 * any(name.startswith("contributing") for name in files)
    ) if available("files") else None)
    ci = {"tox.ini", ".gitlab-ci.yml", "jenkinsfile", "azure-pipelines.yml"}
    category("testing_ci", 10, (
        5 * bool(files & {"tests", "test", "spec"})
        + 5 * bool(files & ci or snapshot.get("ci_runs"))
    ) if available("files") else None)

    for section, category_name in (("issues", "issues"), ("pull_requests", "pull_requests")):
        if not available(section):
            category(category_name, 20, None)
            continue
        rows = snapshot[section]
        open_rows = [row for row in rows if str(row["state"]).lower() == "open"]
        ages = [age for row in open_rows if (age := age_days(row.get("created_at"), now)) is not None]
        inactivity = [age for row in open_rows if (age := age_days(row.get("updated_at"), now)) is not None]
        stale = sum(age >= 90 for age in inactivity)
        metrics[section] = {
            "inspected": len(rows), "open_in_sample": len(open_rows), "stale_in_sample": stale,
            "open_with_known_update": len(inactivity),
            "average_open_age_days": round(mean(ages), 1) if ages else None,
        }
        if not open_rows:
            score = 20
        elif inactivity:
            score = round(20 * (1 - stale / len(inactivity)))
        else:
            score = None
        category(category_name, 20, score)

    dates = [age for row in snapshot.get("commits", []) if (age := age_days(row.get("date"), now)) is not None]
    recent = sum(age <= 90 for age in dates)
    metrics["commits_last_90_days_in_sample"] = recent if dates else None
    archived = snapshot["repository"].get("archived") is True
    category("development_activity", 20, (
        min(20, recent * 2) if available("commits") and dates and not archived else None
    ))

    branch_names = {row["name"] for row in snapshot.get("branches", [])}
    default_branch = snapshot["repository"].get("default_branch")
    metrics["branches_in_sample"] = len(branch_names) if available("branches") else None
    branch_ages = [
        age for row in snapshot.get("branches", []) if row["name"] != default_branch
        and (age := age_days(row.get("head_date"), now)) is not None
    ]
    stale_branches = sum(age >= 90 for age in branch_ages)
    metrics["branch_heads_assessed"] = len(branch_ages)
    metrics["stale_non_default_branches_in_sample"] = stale_branches if branch_ages else None
    category("branch_management", 10, (
        round(10 * (1 - stale_branches / len(branch_ages))) if branch_ages else None
    ))
    metrics["default_branch_in_sample"] = (
        default_branch in branch_names if default_branch and available("branches") else None
    )

    assessed = [value for value in categories.values() if value["score"] is not None]
    maximum = sum(value["maximum"] for value in assessed)
    earned = sum(value["score"] for value in assessed)
    return {
        "scoring_version": 1, "as_of": now.isoformat(), "categories": categories,
        "assessed_points": maximum, "earned_points": earned,
        "score_out_of_100": earned if maximum == 100 else None,
        "metrics": metrics,
    }
