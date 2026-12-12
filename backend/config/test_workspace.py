from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import Client, TestCase, override_settings

from analyses.models import AnalysisJob
from repositories.models import Repository


class WorkspaceTests(TestCase):
    def test_analysis_entry_routes_to_the_workspace_for_signed_in_users(self):
        browser = Client()
        guest = browser.get("/analyze/")
        self.assertRedirects(guest, "/guest", fetch_redirect_response=False)
        self.assertIn("no-store", guest["Cache-Control"])
        browser.force_login(get_user_model().objects.create_user("analysis-entry-user"))
        signed_in = browser.get("/analyze/")
        self.assertRedirects(signed_in, "/workspace/")
        self.assertIn("no-store", signed_in["Cache-Control"])

    def test_registration_validates_and_starts_a_workspace_session(self):
        browser = Client(enforce_csrf_checks=True)
        page = browser.get("/register/")
        self.assertContains(page, "Create an account")
        token = browser.cookies["csrftoken"].value
        fields = {"username": "new-contributor", "password1": "A-Local-Fixture-6742", "csrfmiddlewaretoken": token}
        self.assertContains(browser.post("/register/", {**fields, "password2": "mismatch"}), "didn’t match")
        self.assertRedirects(browser.post("/register/", {
            **fields, "password2": fields["password1"], "next": "//example.com",
        }), "/workspace/")
        self.assertTrue(browser.get("/api/workspace-session/").json()["authenticated"])

    def test_results_are_separate_and_owner_scoped(self):
        users = get_user_model()
        owner = users.objects.create_user("results-owner", password="fixture-password")
        other = users.objects.create_user("other-user")
        repo = Repository.objects.create(owner="example", name="project")
        job = AnalysisJob.objects.create(repository=repo, requester=owner)
        browser = Client()
        results = f"/workspace/results/{job.pk}/?view=evidence&evidence=issues%3A42"
        self.assertContains(browser.get(results), '/sign-in/?next=')
        self.assertRedirects(browser.post("/sign-in/", {
            "username": "results-owner", "password": "fixture-password", "next": results,
        }), results)
        page = browser.get(results)
        self.assertContains(page, f'data-analysis-id="{job.pk}"')
        self.assertContains(page, 'id="analysis-detail"')
        self.assertNotContains(page, 'id="analysis-form"')
        self.assertNotContains(page, "results-owner")
        self.assertNotContains(browser.get("/workspace/"), 'id="analysis-detail"')
        browser.force_login(other)
        self.assertEqual(browser.get(results).status_code, 404)

    @override_settings(CSRF_TRUSTED_ORIGINS=["http://127.0.0.1:3000"])
    def test_frontend_session_supports_csrf_protected_sign_out(self):
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(browser.get("/api/workspace-session/").json(), {"authenticated": False})
        owner = get_user_model().objects.create_user("session-owner")
        browser.force_login(owner)
        session = browser.get("/api/workspace-session/").json()
        self.assertTrue(session["authenticated"])
        response = browser.post(
            "/sign-out/", {"csrfmiddlewaretoken": session["csrfToken"]},
            HTTP_ORIGIN="http://127.0.0.1:3000",
        )
        self.assertRedirects(response, "/")
        self.assertFalse(browser.get("/api/workspace-session/").json()["authenticated"])

    def test_sign_in_preserves_an_analysis_bookmark(self):
        get_user_model().objects.create_user("bookmark-user", password="fixture-password")
        browser = Client()
        bookmark = "/?analysis=a4d049a2-76b7-4d48-8a74-1db98177d520&view=evidence&evidence=issues%3A42"
        self.assertContains(browser.get(bookmark), '/sign-in/?next=')
        self.assertRedirects(browser.post("/sign-in/", {
            "username": "bookmark-user", "password": "fixture-password", "next": bookmark,
        }), bookmark)

    def test_sign_in_unlocks_workspace_and_uses_session_authentication(self):
        get_user_model().objects.create_user("workspace-user", password="fixture-password")
        browser = Client(enforce_csrf_checks=True)
        page = browser.get("/")
        self.assertContains(page, "Sign in")
        self.assertNotContains(page, 'id="analysis-form"')
        token = browser.cookies["csrftoken"].value
        credentials = {"username": "workspace-user", "password": "fixture-password"}
        self.assertEqual(browser.post("/sign-in/", credentials).status_code, 403)
        self.assertRedirects(browser.post("/sign-in/", {**credentials, "csrfmiddlewaretoken": token}), "/")
        workspace = browser.get("/")
        self.assertContains(workspace, 'id="analysis-form"')
        self.assertContains(workspace, 'id="analysis-filters"')
        self.assertContains(workspace, 'id="delete-repository"')
        self.assertNotContains(workspace, "Try a guest analysis")
        self.assertNotContains(workspace, "Create an account")
        self.assertContains(workspace, 'name="repository"')
        self.assertContains(workspace, 'name="status"')
        self.assertContains(workspace, "repopulse/workspace.js")
        self.assertContains(workspace, "repopulse/workspace.css")
        self.assertTrue(finders.find("repopulse/workspace.js"))
        self.assertTrue(finders.find("repopulse/workspace.css"))
        self.assertEqual(browser.get("/api/analyses/", HTTP_ACCEPT="application/json").json(), [])
        self.assertEqual(browser.post("/api/analyses/", {"mode": "quick"}).status_code, 403)
        token = browser.cookies["csrftoken"].value
        self.assertRedirects(browser.post("/sign-out/", {"csrfmiddlewaretoken": token}), "/")
        self.assertEqual(browser.get("/api/analyses/", HTTP_ACCEPT="application/json").status_code, 403)
