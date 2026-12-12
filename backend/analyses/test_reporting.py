from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.test import SimpleTestCase, TransactionTestCase

from .models import AnalysisJob
from .reporting import ReportRecommendations, recommend
from .scoring import calculate_metrics
from .tasks import run_analysis
from . import tests as pipeline_tests


SNAPSHOT = pipeline_tests.SNAPSHOT


class ReportingTests(TransactionTestCase):
    setUp = pipeline_tests.PipelineTests.setUp
    submit = pipeline_tests.PipelineTests.submit

    def test_report_agent_runs_after_specialists_and_all_formats_use_saved_citations(self):
        job_id = self.submit("standard")
        snapshot = {
            **SNAPSHOT,
            "files": [{"id": "file:README.md", "name": "README.md",
                       "url": "https://github.com/django/django/blob/HEAD/README.md"}],
        }
        finding = {
            "title": "<script>alert(1)</script>",
            "explanation": "Root documentation exists.",
            "evidence_ids": ["file:README.md"],
        }
        recommendation = {
            "priority": "high", "action": "Review the README.",
            "rationale": "Confirm it covers setup.", "evidence_ids": ["file:README.md"],
        }
        with (
            self.settings(GEMINI_API_KEY="fixture", REPOPULSE_GEMINI_MODEL="gemini/fixture"),
            patch("analyses.workflow.collect_repository", return_value=snapshot),
            patch("analyses.workflow.analyze_section", side_effect=[[finding], [], [], []]),
            patch("analyses.workflow.recommend", return_value=[recommendation]) as agent,
        ):
            run_analysis(job_id)
            run_analysis(job_id)
        agent.assert_awaited_once()
        self.assertEqual(agent.call_args.args[0]["findings"][0]["title"], finding["title"])
        job = AnalysisJob.objects.get(pk=job_id)
        self.assertEqual(job.status, "completed")
        self.assertEqual(job.report["score"], job.metrics)
        url = f"/api/analyses/{job_id}/report/"
        response = self.client.get(url)
        self.assertEqual(response.json(), job.report)
        self.assertTrue(response.content.startswith(b'{\n  "version":'))
        self.assertEqual(job.report["source"], "report_agent")
        self.assertEqual(job.report["recommendation_source"]["platform"], "Google Gemini")
        target = snapshot["files"][0]["url"]
        self.assertEqual(job.report["recommendations"][0]["evidence"][0]["url"], target)
        html = self.client.get(url, {"output": "html"}, HTTP_ACCEPT="text/html")
        self.assertContains(html, target)
        self.assertContains(html, "&lt;script&gt;")
        self.assertNotContains(html, "<script>")
        self.assertContains(html, "Google Gemini via CrewAI")
        self.assertIn("style-src 'sha256-", html["Content-Security-Policy"])
        markdown = self.client.get(url, {"output": "md"})
        self.assertTrue(markdown["Content-Type"].startswith("text/markdown"))
        self.assertContains(markdown, target)
        self.assertContains(markdown, "| Summary | Value |")
        self.assertContains(markdown, "Google Gemini via CrewAI")
        self.assertEqual(self.client.get(url, {"output": "csv"}).status_code, 400)

    def test_provider_failure_saves_deterministic_report_without_failing_quick_run(self):
        job_id = self.submit()
        with (
            self.settings(GEMINI_API_KEY="fixture", REPOPULSE_GEMINI_MODEL="gemini/fixture"),
            patch("analyses.workflow.collect_repository", return_value=SNAPSHOT),
            patch("analyses.workflow.recommend", side_effect=RuntimeError("provider detail")),
        ):
            run_analysis(job_id)
        job = AnalysisJob.objects.get(pk=job_id)
        self.assertEqual(job.status, "completed")
        self.assertEqual(job.error, "")
        self.assertEqual(job.report["source"], "provider_fallback")
        self.assertEqual(job.report["recommendation_source"]["platform"], "RepoPulse")
        self.assertTrue(job.report["recommendations"])

    def test_day8_report_is_built_from_terminal_checkpoints_only(self):
        job_id = self.submit()
        url = f"/api/analyses/{job_id}/report/"
        self.assertEqual(self.client.get(url).status_code, 409)
        AnalysisJob.objects.filter(pk=job_id).update(
            status="completed", snapshot=SNAPSHOT, metrics=calculate_metrics(SNAPSHOT),
        )
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "legacy")
        self.assertEqual(AnalysisJob.objects.get(pk=job_id).report, {})


class ReportAgentValidationTests(SimpleTestCase):
    async def test_rejects_citations_outside_the_prompt(self):
        parsed = ReportRecommendations.model_validate({"recommendations": [{
            "priority": "high", "action": "Review affected items",
            "rationale": "Check the work", "evidence_ids": ["issues:999"],
        }]})
        agent = SimpleNamespace(kickoff_async=AsyncMock(return_value=SimpleNamespace(pydantic=parsed)))
        with patch("analyses.reporting.LLM"), patch("analyses.reporting.Agent", return_value=agent):
            with self.assertRaisesRegex(ValueError, "unknown evidence IDs"):
                await recommend({"score": {}, "coverage": {}, "findings": [], "recommendations": []})
