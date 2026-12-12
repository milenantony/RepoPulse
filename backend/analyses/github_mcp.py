import json
from datetime import timedelta
from urllib.parse import quote

import httpx
from django.conf import settings
from django.utils import timezone
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .provider_errors import is_rate_limited


class CollectionError(Exception):
    pass


class GitHubRateLimited(CollectionError):
    pass


def rows(payload, *keys):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in (*keys, "data", "result"):
            result = payload.get(key)
            if isinstance(result, list):
                return result
            if isinstance(result, dict):
                try:
                    return rows(result, *keys)
                except CollectionError:
                    continue
    raise CollectionError("GitHub returned an unexpected collection format.")


async def call(session, name, arguments):
    result = await session.call_tool(name, arguments, read_timeout_seconds=timedelta(seconds=20))
    if result.isError:
        if any(is_rate_limited(block.text) for block in result.content if block.type == "text"):
            raise GitHubRateLimited("GitHub rate limit reached. Retry after the limit resets.")
        raise CollectionError(f"GitHub could not provide {name}.")
    if result.structuredContent is not None:
        return result.structuredContent
    for block in result.content:
        if block.type == "text":
            try:
                return json.loads(block.text)
            except ValueError:
                continue
    raise CollectionError(f"GitHub did not return structured data for {name}.")


def evidence_row(section, row, base_url):
    if section in {"issues", "pull_requests"}:
        number = row.get("number")
        if not isinstance(number, int) or number < 1:
            return None
        path = "issues" if section == "issues" else "pull"
        return {
            "id": f"{section}:{number}",
            "url": f"{base_url}/{path}/{number}",
            **{key: row.get(key) for key in (
                "title", "state", "created_at", "updated_at", "closed_at", "merged_at", "draft"
            )},
            "labels": [
                label.get("name") for label in (row.get("labels") or [])
                if isinstance(label, dict)
            ],
        }
    if section == "branches" and isinstance(row.get("name"), str):
        name = row["name"]
        return {
            "id": f"branch:{name}", "name": name,
            "url": f"{base_url}/tree/{quote(name, safe='')}",
        }
    if section == "ci_runs" and isinstance(row.get("id"), int):
        number = row["id"]
        return {
            "id": f"ci:{number}", "url": f"{base_url}/actions/runs/{number}",
            "name": row.get("name"), "status": row.get("status"),
            "conclusion": row.get("conclusion"), "updated_at": row.get("updated_at"),
        }
    if section == "commits" and isinstance(row.get("sha"), str):
        sha = row["sha"]
        commit = row.get("commit") or {}
        return {
            "id": f"commit:{sha}", "url": f"{base_url}/commit/{quote(sha, safe='')}",
            "date": (commit.get("committer") or commit.get("author") or {}).get("date"),
        }
    return None


async def collect_repository(owner, repo, mode, previous=None):
    if not settings.GITHUB_MCP_TOKEN:
        raise CollectionError("GitHub MCP credentials are missing.")
    base_url = f"https://github.com/{owner}/{repo}"
    identity = f"{owner}/{repo}"
    common = {"owner": owner, "repo": repo}
    limit = 20 if mode == "quick" else 100
    branch_limit = 10 if mode == "quick" else 30
    headers = {
        "Authorization": f"Bearer {settings.GITHUB_MCP_TOKEN}",
        "X-MCP-Readonly": "true",
        "X-MCP-Toolsets": "repos,issues,pull_requests,actions",
    }
    async with httpx.AsyncClient(headers=headers, timeout=25) as client:
        async with streamable_http_client(settings.GITHUB_MCP_URL, http_client=client) as streams:
            async with ClientSession(streams[0], streams[1], read_timeout_seconds=timedelta(seconds=20)) as session:
                await session.initialize()
                search = await call(session, "search_repositories", {
                    "query": f"repo:{identity} is:public", "minimal_output": False, "perPage": 5,
                })
                matches = rows(search, "items", "repositories")
                repo_data = next((
                    item for item in matches
                    if (item.get("full_name") or "").casefold() == identity.casefold()
                    and item.get("private") is not True
                    and item.get("visibility", "public") == "public"
                ), None)
                if repo_data is None:
                    raise CollectionError("No matching public GitHub repository was found.")
                snapshot = {
                    "collected_at": timezone.now().isoformat(),
                    "repository": {
                        "id": "repository", "url": base_url,
                        **{key: repo_data.get(key) for key in (
                            "description", "language", "default_branch", "archived", "pushed_at",
                            "stargazers_count", "forks_count", "license",
                        )},
                    },
                    "coverage": {},
                }
                if previous:
                    snapshot.update(previous)
                    snapshot["coverage"] = dict(previous["coverage"])
                calls = [
                    ("files", "get_file_contents", {"path": "/", "fields": ["name", "type", "size"]}, ("entries", "items"), 100),
                    ("issues", "list_issues", {"perPage": limit}, ("issues", "items", "nodes"), limit),
                    ("pull_requests", "list_pull_requests", {"perPage": limit, "state": "all"}, ("pull_requests", "items"), limit),
                    ("branches", "list_branches", {"perPage": branch_limit}, ("branches", "items"), branch_limit),
                    ("commits", "list_commits", {"perPage": limit}, ("commits", "items"), limit),
                    ("ci_runs", "actions_list", {"method": "list_workflow_runs", "perPage": 10}, ("workflow_runs", "items"), 10),
                ]
                rate_limited = False
                for section, tool, args, keys, cap in calls:
                    if snapshot["coverage"].get(section, {}).get("available"):
                        continue
                    try:
                        if rate_limited:
                            snapshot["coverage"][section] = {"available": False, "limit": cap}
                            continue
                        raw = rows(await call(session, tool, common | args), *keys)[:cap]
                        if section == "files":
                            raw = [
                                {"id": f"file:{item['name']}", "name": item["name"], "type": item.get("type"),
                                 "url": f"{base_url}/{('tree' if item.get('type') == 'dir' else 'blob')}/HEAD/{quote(item['name'], safe='')}"}
                                for item in raw if isinstance(item.get("name"), str)
                            ]
                        else:
                            raw = [
                                item for row in raw
                                if (item := evidence_row(section, row, base_url)) is not None
                            ]
                        snapshot[section] = raw
                        snapshot["coverage"][section] = {"available": True, "inspected": len(raw), "limit": cap}
                    except Exception as error:
                        if isinstance(error, GitHubRateLimited) or is_rate_limited(error):
                            rate_limited = True
                        elif not isinstance(error, (CollectionError, TimeoutError, httpx.TimeoutException)):
                            raise
                        snapshot["coverage"][section] = {"available": False, "limit": cap}
                branch_sample = snapshot.get("branches", [])[:5]
                for branch in branch_sample:
                    if rate_limited:
                        break
                    if branch.get("head_date"):
                        continue
                    try:
                        head = await call(session, "get_commit", common | {"sha": branch["name"], "detail": "none"})
                        commit = head.get("commit") or {}
                        branch["head_date"] = (commit.get("committer") or commit.get("author") or {}).get("date")
                    except Exception as error:
                        if isinstance(error, GitHubRateLimited) or is_rate_limited(error):
                            rate_limited = True
                        elif not isinstance(error, (CollectionError, TimeoutError, httpx.TimeoutException)):
                            raise
                snapshot["coverage"]["branch_heads"] = {
                    "available": "branches" in snapshot and all(branch.get("head_date") for branch in branch_sample),
                    "inspected": sum(bool(branch.get("head_date")) for branch in branch_sample),
                    "limit": 5,
                }
                snapshot["rate_limited"] = rate_limited
                return snapshot
