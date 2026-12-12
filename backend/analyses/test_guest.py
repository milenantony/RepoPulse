import json
from unittest.mock import patch

from django.test import Client, TestCase, override_settings

from repositories.models import Repository

from .models import AnalysisJob


class GuestAnalysisTests(TestCase):
    @override_settings(GEMINI_API_KEY="")
    def test_guest_report_streams_without_saving_repository_or_job(self):
        browser = Client(enforce_csrf_checks=True)
        url = "/api/guest-analysis/"
        payload = {"mode": "quick", "repository_url": "https://github.com/pallets/flask"}
        self.assertEqual(browser.post(url, payload, content_type="application/json").status_code, 403)
        token = browser.get(url).json()["csrfToken"]
        snapshot = {
            "collected_at": "2026-12-12T00:00:00+00:00",
            "repository": {"id": "repository", "url": payload["repository_url"]},
            "coverage": {"files": {"available": True}},
            "files": [{"id": "file:README.md", "name": "README.md"}],
        }
        with patch("analyses.workflow.collect_repository", return_value=snapshot):
            response = browser.post(url, payload, content_type="application/json", HTTP_X_CSRFTOKEN=token)
            self.assertTrue(response.streaming)
            self.assertIn("no-store", response["Cache-Control"])
            events = [json.loads(line) for line in response.streaming_content]
        self.assertEqual(events[0]["type"], "progress")
        self.assertEqual(events[-1]["status"], "completed")
        self.assertEqual(events[-1]["report"]["repository"], payload["repository_url"])
        self.assertFalse(AnalysisJob.objects.exists())
        self.assertFalse(Repository.objects.exists())
        self.assertNotIn("_auth_user_id", browser.session)
