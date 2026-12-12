from contextlib import asynccontextmanager
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from celery.contrib.testing.worker import start_worker

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TransactionTestCase
from rest_framework.test import APIClient

from .github_mcp import CollectionError, collect_repository
from .models import AnalysisJob
from .workflow import Findings, analyze_section
from .tasks import run_analysis
from config.celery import app as celery_app


SNAPSHOT = {
    "collected_at": "2026-12-11T12:00:00+00:00",
    "repository": {"id": "repository", "default_branch": "main"},
    "files": [{"id": "file:README.md", "name": "README.md"}],
    "issues": [],
    "pull_requests": [],
    "branches": [{"id": "branch:main", "name": "main"}],
    "commits": [{"id": "commit:abc", "date": "2026-12-10T12:00:00Z"}],
    "coverage": {
        name: {"available": True}
        for name in ("files", "issues", "pull_requests", "branches", "commits")
    },
}


class PipelineTests(TransactionTestCase):
    def setUp(self):
        users = get_user_model()
        self.owner = users.objects.create_user("pipeline-owner")
        self.other = users.objects.create_user("pipeline-other")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def submit(self, mode="quick"):
        with patch("analyses.tasks.run_analysis.apply_async") as publish:
            response = self.client.post(
                "/api/analyses/",
                {"repository_url": "https://github.com/django/django", "mode": mode},
            )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["status"], "queued")
        publish.assert_called_once()
        return response.data["id"]

    def test_background_job_checkpoints_survive_duplicate_delivery(self):
        job_id = self.submit()
        with patch("analyses.workflow.collect_repository", return_value=SNAPSHOT) as collect:
            run_analysis(job_id)
            run_analysis(job_id)
        collect.assert_awaited_once()
        response = self.client.get(f"/api/analyses/{job_id}/status/")
        self.assertEqual(response.data["status"], "completed")
        self.assertEqual(response.data["progress"], 100)
        result = self.client.get(f"/api/analyses/{job_id}/results/").data
        self.assertEqual(result["metrics"]["categories"]["documentation"]["score"], 10)

    def test_specialist_failure_is_partial_and_retry_reuses_checkpoints(self):
        job_id = self.submit("standard")
        with self.settings(GEMINI_API_KEY="fixture", REPOPULSE_GEMINI_MODEL="gemini/fixture"), patch("analyses.workflow.recommend", side_effect=ValueError):
            with patch("analyses.workflow.collect_repository", return_value=SNAPSHOT):
                with patch("analyses.workflow.analyze_section", side_effect=[[], [], ValueError(), []]):
                    run_analysis(job_id)
            self.assertEqual(AnalysisJob.objects.get(pk=job_id).status, "partial")
            with patch("analyses.tasks.run_analysis.apply_async") as publish:
                self.assertEqual(self.client.post(f"/api/analyses/{job_id}/retry/").status_code, 202)
            publish.assert_called_once_with(args=[str(job_id), 1], retry=False)
            with patch("analyses.workflow.collect_repository") as collect:
                with patch("analyses.workflow.analyze_section", return_value=[]) as agent:
                    run_analysis(job_id)
                    agent.assert_not_called()
                    run_analysis(job_id, 1)
            collect.assert_not_called()
            agent.assert_awaited_once()
        self.assertEqual(AnalysisJob.objects.get(pk=job_id).status, "completed")

    def test_gemini_throttling_stops_provider_calls_and_keeps_report(self):
        job_id = self.submit("standard")
        with self.settings(GEMINI_API_KEY="fixture", REPOPULSE_GEMINI_MODEL="gemini/fixture"):
            with patch("analyses.workflow.collect_repository", return_value=SNAPSHOT):
                with patch("analyses.workflow.analyze_section", side_effect=ValueError("RESOURCE_EXHAUSTED")) as agent:
                    with patch("analyses.workflow.recommend") as recommend:
                        run_analysis(job_id)
        agent.assert_awaited_once()
        recommend.assert_not_called()
        job = AnalysisJob.objects.get(pk=job_id)
        self.assertEqual(job.status, "partial")
        self.assertIn("Gemini rate limit", job.error)
        for output in ("json", "md", "html"):
            self.assertEqual(self.client.get(f"/api/analyses/{job_id}/report/?output={output}").status_code, 200)

    def test_every_analysis_endpoint_is_scoped_to_owner(self):
        job_id = self.submit()
        anonymous = APIClient()
        for path in ("/api/analyses/", f"/api/analyses/{job_id}/report/"):
            self.assertIn(anonymous.get(path).status_code, (401, 403))
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/analyses/").data, [])
        for suffix in ("", "status/", "results/", "report/"):
            self.assertEqual(self.client.get(f"/api/analyses/{job_id}/{suffix}").status_code, 404)
        self.assertEqual(self.client.post(f"/api/analyses/{job_id}/retry/").status_code, 404)

    def test_publish_failure_can_be_retried(self):
        with patch("analyses.tasks.run_analysis.apply_async", side_effect=ConnectionError):
            response = self.client.post(
                "/api/analyses/",
                {"repository_url": "https://github.com/django/django", "mode": "quick"},
            )
        job_id = response.data["id"]
        self.assertEqual(response.data["status"], "failed")
        self.assertEqual(AnalysisJob.objects.get(pk=job_id).stage, "broker_unavailable")
        with patch("analyses.tasks.run_analysis.apply_async"):
            self.assertEqual(self.client.post(f"/api/analyses/{job_id}/retry/").status_code, 202)
            self.assertEqual(self.client.post(f"/api/analyses/{job_id}/retry/").status_code, 409)

    def test_celery_worker_consumes_a_job_from_the_test_broker(self):
        with celery_app.connection_for_write("memory://") as connection:
            original_url = celery_app.conf.broker_url
            celery_app.conf.broker_url = connection.as_uri()
            try:
                with patch("analyses.workflow.collect_repository", return_value=SNAPSHOT) as collect:
                    with start_worker(celery_app, perform_ping_check=False):
                        response = self.client.post(
                            "/api/analyses/",
                            {"repository_url": "https://github.com/django/django", "mode": "quick"},
                        )
                        self.assertEqual(response.status_code, 202)
                        deadline = monotonic() + 10
                        while monotonic() < deadline:
                            job = AnalysisJob.objects.get(pk=response.data["id"])
                            if job.status in {"completed", "partial", "failed"}:
                                break
                            sleep(0.1)
                    collect.assert_awaited_once()
            finally:
                celery_app.conf.broker_url = original_url
        self.assertEqual(AnalysisJob.objects.get(pk=response.data["id"]).status, "completed")


class ProviderBoundaryTests(SimpleTestCase):
    async def test_mcp_reads_public_repository_and_builds_its_own_links(self):
        calls = {
            "search_repositories": {"items": [{"full_name": "Django/Django", "private": False}]},
            "get_file_contents": [{"name": "README.rst", "type": "file"}],
            "list_issues": {"issues": [{"number": 42, "state": "OPEN", "html_url": "https://example.com"}]},
            "list_pull_requests": [],
            "list_branches": [],
            "list_commits": [],
            "actions_list": {"workflow_runs": []},
        }
        called = []

        async def tool(name, arguments, **options):
            called.append(name)
            if calls[name] is None:
                return SimpleNamespace(
                    isError=True, content=[SimpleNamespace(type="text", text="API rate limit exceeded")]
                )
            return SimpleNamespace(isError=False, structuredContent=calls[name])

        @asynccontextmanager
        async def streams(*args, **kwargs):
            yield (None, None, None)

        @asynccontextmanager
        async def session(*args, **kwargs):
            yield SimpleNamespace(initialize=AsyncMock(), call_tool=tool)

        with self.settings(GITHUB_MCP_TOKEN="fixture"):
            with patch("analyses.github_mcp.streamable_http_client", streams):
                with patch("analyses.github_mcp.ClientSession", session):
                    snapshot = await collect_repository("django", "django", "quick")
                    called.clear()
                    calls["list_issues"] = None
                    partial = await collect_repository("django", "django", "quick")
                    self.assertEqual(called, ["search_repositories", "get_file_contents", "list_issues"])
                    self.assertTrue(partial["rate_limited"])
                    self.assertTrue(partial["coverage"]["files"]["available"])
                    self.assertFalse(partial["coverage"]["commits"]["available"])
                    calls["search_repositories"]["items"][0]["private"] = True
                    with self.assertRaises(CollectionError):
                        await collect_repository("django", "django", "quick")
        self.assertEqual(snapshot["issues"][0]["id"], "issues:42")
        self.assertEqual(snapshot["issues"][0]["url"], "https://github.com/django/django/issues/42")

    async def test_agent_output_with_unknown_citation_is_rejected(self):
        result = Findings.model_validate({"findings": [{
            "title": "Issue evidence", "explanation": "Sample finding",
            "evidence_ids": ["issues:99"],
        }]})
        agent = SimpleNamespace(kickoff_async=AsyncMock(return_value=SimpleNamespace(pydantic=result)))
        with patch("analyses.workflow.LLM"), patch("analyses.workflow.Agent", return_value=agent):
            with self.assertRaisesRegex(ValueError, "unknown evidence IDs"):
                await analyze_section({"issues": [{"id": "issues:42"}]}, "Issues", ("issues",), "Analyze")
