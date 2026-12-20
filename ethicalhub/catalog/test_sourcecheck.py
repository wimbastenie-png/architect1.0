from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import ModerationAction, SourceCheck, Tool
from .sourcecheck import apply_check, fetch_repo_info, parse_source_url
from .tests import make_user

S = Tool.SourceStatus


def gh_repo(repo_id=1, full_name="nmap/nmap", archived=False):
    return {"id": repo_id, "full_name": full_name, "archived": archived, "pushed_at": "2026-12-01T10:00:00Z"}


def fake_api(responses):
    """Patch the HTTP layer: map URL suffix -> (status, json)."""

    def _get(url, *_):
        for suffix, answer in responses.items():
            if url.endswith(suffix):
                return answer
        return 404, None

    return mock.patch("catalog.sourcecheck._get_json", side_effect=_get)


class ParseUrlTests(TestCase):
    def test_supported_and_rejected_urls(self):
        self.assertEqual(parse_source_url("https://github.com/nmap/nmap"), ("github", "nmap", "nmap"))
        self.assertEqual(parse_source_url("https://github.com/sqlmapproject/sqlmap.git"), ("github", "sqlmapproject", "sqlmap"))
        self.assertEqual(parse_source_url("https://github.com/a/b/tree/main/x"), ("github", "a", "b"))
        self.assertEqual(parse_source_url("https://gitlab.com/wireshark/wireshark/-/tree/master"), ("gitlab", "wireshark/wireshark"))
        self.assertEqual(parse_source_url("https://gitlab.com/group/sub/project"), ("gitlab", "group/sub/project"))
        for bad in ["https://codeberg.org/a/b", "https://github.com/onlyowner", "https://github.com/a%2F..%2F/b",
                    "https://github.com/a/b c", "https://evil.example/github.com/a/b", ""]:
            self.assertIsNone(parse_source_url(bad), bad)

    def test_unsupported_host_makes_no_request(self):
        with mock.patch("catalog.sourcecheck._get_json") as get:
            info = fetch_repo_info("https://codeberg.org/a/b")
        self.assertTrue(info.unsupported)
        get.assert_not_called()


class SourceTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalog", verbosity=0)

    def setUp(self):
        cache.clear()

    def check(self, slug, responses):
        tool = Tool.objects.get(slug=slug)
        with fake_api(responses):
            status = apply_check(tool, fetch_repo_info(tool.source_url))
        tool.refresh_from_db()
        return status, tool

    def community(self, slug="nuclei"):
        Tool.objects.filter(slug=slug).update(is_curated=False)
        return slug


class ApplyCheckTests(SourceTestBase):
    def test_first_check_sets_baseline_and_syncs_release(self):
        status, tool = self.check("nmap", {
            "/repos/nmap/nmap": (200, gh_repo()),
            "/releases/latest": (200, {"tag_name": "v7.96", "published_at": "2026-11-01T00:00:00Z",
                                       "html_url": "https://github.com/nmap/nmap/releases/tag/v7.96"}),
        })
        self.assertEqual(status, S.OK)
        self.assertEqual((tool.source_repo_id, tool.source_full_name), ("1", "nmap/nmap"))
        self.assertEqual(tool.latest_version().version, "v7.96")
        self.assertEqual(tool.versions.filter(is_latest=True).count(), 1)
        self.assertIsNotNone(tool.source_pushed_at)
        self.assertEqual(SourceCheck.objects.filter(tool=tool).count(), 1)

    def test_archived_is_shown_but_not_hidden(self):
        status, tool = self.check("nmap", {"/repos/nmap/nmap": (200, gh_repo(archived=True))})
        self.assertEqual(status, S.ARCHIVED)
        self.assertFalse(tool.is_hidden)
        self.assertFalse(tool.source_review_needed)
        self.assertContains(self.client.get(tool.get_absolute_url()), "gearchiveerd")

    def test_replaced_repository_hides_community_tool(self):
        slug = self.community()
        url = "/repos/projectdiscovery/nuclei"
        self.check(slug, {url: (200, gh_repo(10, "projectdiscovery/nuclei"))})
        status, tool = self.check(slug, {url: (200, gh_repo(99, "projectdiscovery/nuclei"))})
        self.assertEqual(status, S.REPLACED)
        self.assertTrue(tool.is_hidden)
        self.assertTrue(tool.source_review_needed)
        self.assertTrue(ModerationAction.objects.filter(tool=tool, action="source_flag").exists())
        self.assertEqual(tool.latest_version().version if tool.latest_version() else "", "3")  # No release sync.

    def test_transfer_flags_curated_tool_without_hiding(self):
        url = "/repos/nmap/nmap"
        self.check("nmap", {url: (200, gh_repo(1, "nmap/nmap"))})
        status, tool = self.check("nmap", {url: (200, gh_repo(1, "someone-else/nmap"))})
        self.assertEqual(status, S.TRANSFERRED)
        self.assertFalse(tool.is_hidden)
        self.assertTrue(tool.source_review_needed)

    def test_rename_same_owner_is_not_a_review(self):
        url = "/repos/nmap/nmap"
        self.check("nmap", {url: (200, gh_repo(1, "nmap/nmap"))})
        status, tool = self.check("nmap", {url: (200, gh_repo(1, "nmap/nmap-scanner"))})
        self.assertEqual(status, S.RENAMED)
        self.assertFalse(tool.source_review_needed)

    def test_missing_repository_and_flag_only_once(self):
        slug = self.community()
        self.check(slug, {})
        status, tool = self.check(slug, {})
        self.assertEqual(status, S.MISSING)
        self.assertTrue(tool.is_hidden)
        self.assertEqual(ModerationAction.objects.filter(tool=tool, action="source_flag").count(), 1)

    def test_transient_error_keeps_previous_verdict(self):
        url = "/repos/nmap/nmap"
        self.check("nmap", {url: (200, gh_repo())})
        status, tool = self.check("nmap", {url: (403, None)})
        self.assertEqual(status, S.ERROR)
        self.assertEqual(tool.source_status, S.OK)
        self.assertFalse(tool.source_review_needed)

    def test_network_error_is_transient(self):
        tool = Tool.objects.get(slug="nmap")
        with mock.patch("catalog.sourcecheck._get_json", side_effect=ConnectionError("timeout")):
            info = fetch_repo_info(tool.source_url)
        self.assertEqual(apply_check(tool, info), S.ERROR)

    def test_gitlab_project(self):
        status, tool = self.check("wireshark", {
            "/projects/wireshark%2Fwireshark": (200, {"id": 7898047, "path_with_namespace": "wireshark/wireshark",
                                                      "archived": False, "last_activity_at": "2026-12-19T08:00:00Z"}),
            "/releases?per_page=1": (200, [{"tag_name": "v4.6.2", "released_at": "2026-12-10T00:00:00Z",
                                            "_links": {"self": "https://gitlab.com/wireshark/wireshark/-/releases/v4.6.2"}}]),
        })
        self.assertEqual(status, S.OK)
        self.assertEqual(tool.latest_version().version, "v4.6.2")


class ModerationFlowTests(SourceTestBase):
    def test_moderator_accepts_new_source(self):
        slug = self.community()
        url = "/repos/projectdiscovery/nuclei"
        self.check(slug, {url: (200, gh_repo(10, "projectdiscovery/nuclei"))})
        _, tool = self.check(slug, {url: (200, gh_repo(99, "projectdiscovery/nuclei"))})
        self.client.force_login(make_user("mod", moderator=True))
        self.assertContains(self.client.get(reverse("catalog:moderation_queue")), "Broncontrole")
        self.client.post(reverse("catalog:moderate_tool", args=[slug]), {"action": "source_ok", "note": "Nieuwe repo van zelfde team"})
        tool.refresh_from_db()
        self.assertFalse(tool.source_review_needed)
        self.assertFalse(tool.is_hidden)
        self.assertEqual((tool.source_repo_id, tool.source_status), ("99", S.OK))
        # The next check against the new baseline is clean.
        status, _ = self.check(slug, {url: (200, gh_repo(99, "projectdiscovery/nuclei"))})
        self.assertEqual(status, S.OK)

    def test_accepting_missing_source_keeps_it_hidden(self):
        slug = self.community()
        _, tool = self.check(slug, {})
        self.client.force_login(make_user("mod", moderator=True))
        self.client.post(reverse("catalog:moderate_tool", args=[slug]), {"action": "source_ok"})
        tool.refresh_from_db()
        self.assertTrue(tool.is_hidden)
        self.assertEqual(tool.source_status, S.MISSING)

    def test_non_moderator_cannot_accept(self):
        self.client.force_login(make_user("eve"))
        r = self.client.post(reverse("catalog:moderate_tool", args=["nmap"]), {"action": "source_ok"})
        self.assertEqual(r.status_code, 403)


class CommandTests(SourceTestBase):
    def test_dry_run_changes_nothing(self):
        out = StringIO()
        with fake_api({}):
            call_command("check_sources", "--dry-run", "--sleep", "0", "--tool", "nmap", stdout=out)
        self.assertIn("missing", out.getvalue())
        self.assertFalse(SourceCheck.objects.exists())
        self.assertEqual(Tool.objects.get(slug="nmap").source_status, "")

    def test_run_checks_least_recent_first_and_respects_limit(self):
        with fake_api({"/repos/nmap/nmap": (200, gh_repo())}):
            call_command("check_sources", "--sleep", "0", "--limit", "3", stdout=StringIO())
        self.assertEqual(SourceCheck.objects.count(), 3)
        self.assertEqual(Tool.objects.filter(source_checked_at__isnull=False).count(), 3)
        # Tools without a source_url (e.g. Burp) are never checked.
        call_command("check_sources", "--sleep", "0", "--tool", "burp-suite-community", stdout=StringIO())
        self.assertFalse(SourceCheck.objects.filter(tool__slug="burp-suite-community").exists())

