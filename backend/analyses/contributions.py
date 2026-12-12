from .reporting import readiness_report


CHECKLIST_ACTIONS = {
    "readme": ("Read the README", "Look for setup and test instructions."),
    "contributing_guide": ("Check the contribution guide", "Review the maintainer’s submission and review process."),
    "code_of_conduct": ("Review the code of conduct", "Check the project’s community expectations."),
    "license_file": ("Check the license", "Review the terms that apply to your contribution."),
    "starter_issues": ("Pick a candidate issue", "Check the issue’s current status and discussion before starting."),
}


def contribution_checklist(job):
    readiness = readiness_report(job)
    completed = set(job.checklist_completions.values_list("item", flat=True))
    return {
        "as_of": readiness["as_of"],
        "archived": readiness["archived"],
        "repository": job.repository.url,
        "items": [
            {
                "id": key, "title": title, "description": description,
                "status": readiness["signals"][key]["status"],
                "evidence": readiness["signals"][key]["evidence"][:5],
                "completed": key in completed,
            }
            for key, (title, description) in CHECKLIST_ACTIONS.items()
        ],
    }
