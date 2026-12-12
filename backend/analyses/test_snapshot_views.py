from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from repositories.models import Repository

from .models import AnalysisJob
from .scoring import calculate_metrics


class SnapshotViewTests(TestCase):
    def test_deleting_saved_repository_only_removes_confirmed_owner_runs(self):
        job = self.save_job()
        another = self.save_job()
        private = self.save_job(requester=self.other)
        job.checklist_completions.create(item="starter_issues")
        url = "/api/analyses/repository/"
        data = {"repository_url": self.repo.url, "analysis_ids": [str(job.pk)]}
        self.assertEqual(self.client.delete(url, data, format="json").status_code, 409)
        data["analysis_ids"].append(str(another.pk))
        another.status = AnalysisJob.Status.RUNNING
        another.save(update_fields=["status"])
        self.assertEqual(self.client.delete(url, data, format="json").status_code, 409)
        another.status = AnalysisJob.Status.COMPLETED
        another.save(update_fields=["status"])
        self.assertEqual(self.client.delete(url, data, format="json").status_code, 204)
        self.assertEqual(list(AnalysisJob.objects.values_list("pk", flat=True)), [private.pk])
        self.assertTrue(Repository.objects.filter(pk=self.repo.pk).exists())
        self.assertFalse(job.checklist_completions.exists())

    def setUp(self):
        users = get_user_model()
        self.owner = users.objects.create_user("snapshot-owner")
        self.other = users.objects.create_user("snapshot-other")
        self.repo = Repository.objects.create(owner="pallets", name="flask")
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def save_job(self, *, requester=None, number=1, files_available=True):
        snapshot = {
            "collected_at": "2026-12-12T00:00:00+00:00",
            "repository": {"id": "repository", "archived": False},
            "coverage": {
                "files": {"available": files_available},
                "issues": {"available": True},
            },
            "files": [
                {"id": "file:CONTRIBUTING.md", "name": "CONTRIBUTING.md", "type": "file",
                 "url": f"{self.repo.url}/blob/HEAD/CONTRIBUTING.md"},
            ] if files_available else [],
            "issues": [
                {"id": f"issues:{number}", "state": "OPEN", "labels": ["Good First Issue"],
                 "url": f"{self.repo.url}/issues/{number}"},
            ],
        }
        return AnalysisJob.objects.create(
            repository=self.repo, requester=requester or self.owner, status=AnalysisJob.Status.COMPLETED,
            snapshot=snapshot, metrics=calculate_metrics(snapshot),
        )

    def test_readiness_and_evidence_preserve_sample_limits(self):
        job = self.save_job()
        url = f"/api/analyses/{job.pk}/"
        readiness = self.client.get(url + "readiness/").json()
        self.assertEqual(readiness["signals"]["readme"]["status"], "not_observed")
        reference, = readiness["signals"]["contributing_guide"]["evidence"]
        self.assertEqual(self.client.get(url + "evidence/", {"id": reference["id"]}).json()["record"]["url"],
                         reference["url"])
        issues = self.client.get(url + "evidence/", {"section": "issues"}).json()["sections"]
        self.assertEqual(list(issues), ["issues"])
        self.assertEqual(len(issues["issues"]["records"]), 1)
        self.assertEqual(self.client.get(url + "evidence/", {"section": "unknown"}).status_code, 400)
        self.assertEqual(self.client.get(url + "evidence/", {"id": "issues:404"}).status_code, 404)
        report = self.client.get(url + "report/", {"output": "pdf"}, HTTP_ACCEPT="application/pdf")
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report["Content-Type"], "application/pdf")
        self.assertTrue(report.content.startswith(b"%PDF-"))
        self.assertIn(str(job.pk), report["Content-Disposition"])

    def test_history_diff_and_reports_are_owner_scoped(self):
        previous = self.save_job()
        private = self.save_job(requester=self.other)
        current = self.save_job(number=2, files_available=False)
        url = f"/api/analyses/{current.pk}/"
        history = self.client.get(url + "history/", {"limit": 1}).json()
        self.assertEqual(history["count"], 2)
        self.assertEqual([row["id"] for row in history["results"]], [str(current.pk)])
        self.assertTrue(history["next"])

        diff = self.client.get(url + "diff/").json()
        self.assertEqual(diff["base"]["id"], str(previous.pk))
        self.assertEqual(diff["sections"]["files"], {"comparable": False})
        self.assertEqual(diff["sections"]["issues"]["entered_sample"], ["issues:2"])
        self.assertEqual(diff["sections"]["issues"]["left_sample"], ["issues:1"])
        self.assertEqual(self.client.get(url + "diff/", {"base": private.pk}).status_code, 404)
        self.assertEqual(self.client.get(url + "diff/", {"base": "invalid"}).status_code, 400)
        self.assertEqual(self.client.get(url + "readiness/").json()["signals"]["readme"]["status"], "unknown")

        self.client.force_authenticate(self.other)
        for suffix in ("readiness/", "evidence/", "history/", "diff/", "report/?output=pdf"):
            self.assertEqual(self.client.get(url + suffix).status_code, 404)

    def test_checklist_saves_idempotent_updates_and_is_scoped(self):
        job = self.save_job()
        url = f"/api/analyses/{job.pk}/checklist/"
        checklist = self.client.get(url).json()
        tasks = {item["id"]: item for item in checklist["items"]}
        self.assertFalse(tasks["starter_issues"]["completed"])
        self.assertEqual(tasks["starter_issues"]["evidence"][0]["id"], "issues:1")
        for _ in range(2):
            response = self.client.put(url, {"item": "starter_issues", "completed": True}, format="json")
            self.assertEqual(response.status_code, 200)
        self.assertEqual(job.checklist_completions.count(), 1)
        self.assertTrue(self.client.get(url).json()["items"][-1]["completed"])
        self.assertEqual(self.client.put(url, {"item": "starter_issues", "completed": "false"}, format="json").status_code, 400)
        self.assertEqual(self.client.put(url, {"item": ["unknown"], "completed": True}, format="json").status_code, 400)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.put(url, {"item": "starter_issues", "completed": False}, format="json").status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.put(url, {"item": "starter_issues", "completed": False}, format="json").status_code, 200)
        self.assertFalse(self.client.get(url).json()["items"][-1]["completed"])

    def test_trends_include_coverage_gaps_and_omit_incomparable_deltas(self):
        old, newer, gap, changed_mode = [self.save_job() for _ in range(4)]
        private = self.save_job(requester=self.other)
        for day, (job, score) in enumerate(zip((old, newer, gap, changed_mode), (70, 80, None, 95)), start=1):
            job.metrics.update(as_of=f"2026-12-{day:02}T00:00:00+00:00", score_out_of_100=score)
            if job == changed_mode:
                job.mode = AnalysisJob.Mode.QUICK
            job.save(update_fields=["metrics", "mode"])
        points = self.client.get(f"/api/analyses/{newer.pk}/trends/").json()["points"]
        self.assertEqual([point["id"] for point in points], [str(job.pk) for job in (old, newer, gap, changed_mode)])
        self.assertEqual([point["score_delta"] for point in points], [None, 10, None, None])
        self.assertIsNone(points[2]["score"])
        self.assertEqual(points[0]["readiness"]["starter_issues"], "observed")
        self.assertEqual(self.client.get(f"/api/analyses/{private.pk}/trends/").status_code, 404)
