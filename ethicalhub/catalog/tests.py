from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from unittest import skipUnless

from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile, record_acceptance

from .models import ModerationAction, OutboundClick, Report, Tool
from .screening import flag_reasons, validate_public_url

STRONG = "Zeer-sterk-wachtwoord-42!"


def make_user(name, *, terms=True, moderator=False):
    user = User.objects.create_user(name, password=STRONG)
    Profile.objects.create(user=user)
    if terms:
        class R:  # Minimal request stand-in for record_acceptance.
            META = {"REMOTE_ADDR": "127.0.0.1"}
        record_acceptance(user, R, confirmed_authorization=True)
    if moderator:
        user.groups.add(Group.objects.get(name="Moderatoren"))
    return user


SUBMISSION = {
    "name": "SuperRecon",
    "level": "beginner",
    "summary": "Een tool die subdomeinen opsomt via passieve bronnen.",
    "purpose": "Passieve asset discovery voor je eigen organisatie of binnen een bugbounty-scope, zonder actieve scans.",
    "legal_notes": "Alleen voor eigen domeinen of domeinen in scope.",
    "install_instructions": "pip install superrecon en daarna superrecon --help",
    "practice_environment": "Je eigen domein of een bugbounty-scope.",
    "source_url": "https://github.com/example/superrecon",
    "tags": "osint, dns",
    "confirm_policy": "on",
    "confirm_official": "on",
}


class BaseTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalog", verbosity=0)

    def setUp(self):
        cache.clear()


class ScreeningTests(TestCase):
    def test_rejects_binary_and_bad_hosts(self):
        for url in [
            "http://github.com/a/b",
            "https://github.com/a/b/releases/download/v1/tool.exe",
            "https://pastebin.com/abc",
            "https://1.2.3.4/x",
            "https://user:pw@github.com/a/b",
            "https://evil.onion/x",
        ]:
            with self.assertRaises(ValidationError, msg=url):
                validate_public_url(url)

    def test_source_must_be_code_host(self):
        with self.assertRaises(ValidationError):
            validate_public_url("https://example.com/tool", require_code_host=True)
        self.assertTrue(validate_public_url("https://github.com/nmap/nmap", require_code_host=True))

    def test_flags_risky_terms_without_false_positive_on_substrings(self):
        self.assertIn("trefwoord: ransomware", flag_reasons({"a": "Builds ransomware payloads"}))
        self.assertEqual(flag_reasons({"a": "Profound analysis of refunds"}), [])  # 'fud' inside words


class CatalogBrowseTests(BaseTest):
    def test_list_search_filter_and_detail(self):
        r = self.client.get(reverse("catalog:tool_list"), {"q": "nmap"})
        self.assertContains(r, "Nmap")
        r = self.client.get(reverse("catalog:tool_list"), {"category": "forensics"})
        self.assertContains(r, "Autopsy")
        self.assertNotContains(r, "Hashcat")
        r = self.client.get(reverse("catalog:tool_detail", args=["ghidra"]))
        self.assertContains(r, "Juridische kanttekeningen")

    def test_security_headers(self):
        r = self.client.get(reverse("core:home"))
        self.assertIn("default-src 'self'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")


class OutboundTests(BaseTest):
    def test_interstitial_then_logged_redirect(self):
        url = reverse("catalog:outbound", args=["nmap", "source"])
        r = self.client.get(url)
        self.assertContains(r, "Je gaat naar een externe bron")
        self.assertEqual(OutboundClick.objects.count(), 0)
        r = self.client.post(url, {"ack": "1"})
        self.assertRedirects(r, "https://github.com/nmap/nmap", fetch_redirect_response=False)
        click = OutboundClick.objects.get()
        self.assertEqual(len(click.ip_hash), 32)
        self.assertNotIn("127.0.0.1", click.ip_hash)

    def test_unknown_kind_is_404(self):
        self.assertEqual(self.client.get(reverse("catalog:outbound", args=["nmap", "evil"])).status_code, 404)

    @override_settings(RATE_LIMITS={**settings.RATE_LIMITS, "outbound": (2, 3600)})
    def test_rate_limited(self):
        url = reverse("catalog:outbound", args=["nmap", "source"])
        codes = [self.client.post(url, {"ack": "1"}).status_code for _ in range(3)]
        self.assertEqual(codes, [302, 302, 429])


class SearchTests(BaseTest):
    def _names(self, **params):
        r = self.client.get(reverse("catalog:tool_list"), params)
        return [t.name for t in r.context["page"]]

    def test_name_match_ranks_first(self):
        names = self._names(q="nmap")
        self.assertEqual(names[0], "Nmap")

    def test_searches_tags_categories_and_prose(self):
        self.assertIn("sqlmap", self._names(q="sqli"))  # Tag.
        self.assertIn("Autopsy", self._names(q="forensics"))  # Category name.
        self.assertIn("Hashcat", self._names(q="hash", category="wachtwoorden"))

    def test_no_duplicates_and_explicit_sort_wins(self):
        names = self._names(q="web")
        self.assertEqual(len(names), len(set(names)))
        by_name = list(Tool.objects.filter(name__in=names).order_by("name").values_list("name", flat=True))
        self.assertEqual(self._names(q="web", sort="name"), by_name)

    def test_pending_tools_never_found(self):
        Tool.objects.filter(slug="nmap").update(status=Tool.Status.PENDING)
        self.assertNotIn("Nmap", self._names(q="nmap"))


@skipUnless(connection.vendor == "postgresql", "PostgreSQL full-text search only")
class PostgresFullTextSearchTests(SearchTests):
    def test_plain_words_are_ored_and_ranked(self):
        names = self._names(q="wachtwoorden kraken")
        self.assertIn("John the Ripper", names)
        self.assertIn("Hashcat", names)

    def test_prefix_and_operators(self):
        self.assertIn("Wireshark", self._names(q="wire"))
        self.assertEqual(sorted(self._names(q='"intercepting proxy"')), ["Burp Suite Community Edition", "ZAP"])
        self.assertNotIn("ZAP", self._names(q="web -proxy"))

    def test_tsquery_syntax_in_input_is_harmless(self):
        for q in ["a:* & b", "!!!", "x) | (y", "'; drop table catalog_tool; --"]:
            self.assertEqual(self.client.get(reverse("catalog:tool_list"), {"q": q}).status_code, 200)


class SubmissionTests(BaseTest):
    def test_requires_login_and_terms(self):
        r = self.client.get(reverse("catalog:submit"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("accounts:login"), r["Location"])
        user = make_user("noterms", terms=False)
        self.client.force_login(user)
        r = self.client.get(reverse("catalog:submit"))
        self.assertIn(reverse("accounts:accept_terms"), r["Location"])

    def test_submission_goes_to_moderation_and_is_hidden(self):
        self.client.force_login(make_user("alice"))
        data = {**SUBMISSION, "category": Tool.objects.get(slug="amass").category_id}
        r = self.client.post(reverse("catalog:submit"), data)
        tool = Tool.objects.get(name="SuperRecon")
        self.assertRedirects(r, tool.get_absolute_url())
        self.assertEqual(tool.status, Tool.Status.PENDING)
        self.assertFalse(tool.is_curated)
        self.client.logout()
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 404)
        self.assertContains(self.client.get(reverse("catalog:tool_list"), {"q": "SuperRecon"}), "0 tools")

    def test_sensitive_category_needs_disclosure_and_terms_are_flagged(self):
        self.client.force_login(make_user("bob"))
        exploit_cat = Tool.objects.get(slug="metasploit-framework").category_id
        data = {**SUBMISSION, "name": "X", "category": exploit_cat, "summary": "Ransomware builder for red teams, fully configurable."}
        r = self.client.post(reverse("catalog:submit"), data)
        self.assertContains(r, "disclosure-context")
        data["disclosure_context"] = "Alleen voor CVE-2021-44228, gepatcht sinds december 2021, zie advisory."
        self.client.post(reverse("catalog:submit"), data)
        tool = Tool.objects.get(name="X")
        self.assertIn("ransomware", tool.flag_reasons)

    def test_direct_binary_link_rejected(self):
        self.client.force_login(make_user("carol"))
        data = {**SUBMISSION, "category": 1, "source_url": "https://github.com/x/y/releases/download/1/payload.exe"}
        r = self.client.post(reverse("catalog:submit"), data)
        self.assertContains(r, "niet rechtstreeks naar een bestand")
        self.assertFalse(Tool.objects.filter(name="SuperRecon").exists())

    def test_failed_attempts_do_not_use_daily_quota(self):
        self.client.force_login(make_user("typo"))
        data = {**SUBMISSION, "category": Tool.objects.get(slug="amass").category_id}
        for _ in range(4):  # Invalid attempts (missing summary) must not lock the user out.
            self.client.post(reverse("catalog:submit"), {**data, "summary": ""})
        self.client.post(reverse("catalog:submit"), data)
        self.assertTrue(Tool.objects.filter(name="SuperRecon").exists())

    @override_settings(SUBMISSIONS_PER_DAY=1)
    def test_daily_submission_cap(self):
        self.client.force_login(make_user("busy"))
        data = {**SUBMISSION, "category": Tool.objects.get(slug="amass").category_id}
        self.client.post(reverse("catalog:submit"), data)
        r = self.client.post(reverse("catalog:submit"), {**data, "name": "Other", "source_url": "https://github.com/example/other"})
        self.assertRedirects(r, reverse("accounts:dashboard"))
        self.assertFalse(Tool.objects.filter(name="Other").exists())

    @override_settings(SUBMIT_MIN_ACCOUNT_AGE_HOURS=24)
    def test_new_accounts_must_wait(self):
        self.client.force_login(make_user("newbie"))
        r = self.client.get(reverse("catalog:submit"))
        self.assertRedirects(r, reverse("accounts:dashboard"))

    def test_moderator_approves_but_not_own(self):
        mod = make_user("mod", moderator=True)
        self.client.force_login(mod)
        data = {**SUBMISSION, "category": Tool.objects.get(slug="amass").category_id}
        self.client.post(reverse("catalog:submit"), data)
        tool = Tool.objects.get(name="SuperRecon")
        self.client.post(reverse("catalog:moderate_tool", args=[tool.slug]), {"action": "approve"})
        tool.refresh_from_db()
        self.assertEqual(tool.status, Tool.Status.PENDING)  # Four-eyes principle.
        self.client.force_login(make_user("mod2", moderator=True))
        self.client.post(reverse("catalog:moderate_tool", args=[tool.slug]), {"action": "approve", "note": "ok"})
        tool.refresh_from_db()
        self.assertEqual(tool.status, Tool.Status.APPROVED)
        self.assertTrue(ModerationAction.objects.filter(tool=tool, action="approve").exists())

    def test_non_moderator_cannot_moderate(self):
        self.client.force_login(make_user("eve"))
        self.assertEqual(self.client.get(reverse("catalog:moderation_queue")).status_code, 403)
        r = self.client.post(reverse("catalog:moderate_tool", args=["nmap"]), {"action": "hide"})
        self.assertEqual(r.status_code, 403)


class ReportTests(BaseTest):
    def _community_tool(self):
        tool = Tool.objects.get(slug="dvwa")
        tool.is_curated = False
        tool.save()
        return tool

    def test_auto_hide_after_threshold_for_community_tools(self):
        tool = self._community_tool()
        for i in range(3):
            self.client.force_login(make_user(f"rep{i}"))
            self.client.post(reverse("catalog:report", args=[tool.slug]), {"reason": "malware", "details": "Repo bevat een stealer."})
        tool.refresh_from_db()
        self.assertTrue(tool.is_hidden)
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 404)

    @override_settings(REPORT_MIN_ACCOUNT_AGE_HOURS=72)
    def test_new_accounts_cannot_trigger_auto_hide(self):
        tool = self._community_tool()
        for i in range(3):
            self.client.force_login(make_user(f"fresh{i}"))
            self.client.post(reverse("catalog:report", args=[tool.slug]), {"reason": "malware", "details": "Brigading door wegwerpaccounts."})
        tool.refresh_from_db()
        self.assertFalse(tool.is_hidden)
        self.assertEqual(Report.objects.filter(tool=tool).count(), 3)  # Reports still reach moderators.

    def test_curated_tools_escalate_instead_of_hide(self):
        tool = Tool.objects.get(slug="nmap")
        for i in range(3):
            self.client.force_login(make_user(f"b{i}"))
            self.client.post(reverse("catalog:report", args=[tool.slug]), {"reason": "malware", "details": "Brigading-test melding."})
        tool.refresh_from_db()
        self.assertFalse(tool.is_hidden)
        self.assertTrue(ModerationAction.objects.filter(tool=tool, action="escalate").exists())

    def test_one_open_report_per_user(self):
        self.client.force_login(make_user("dup"))
        url = reverse("catalog:report", args=["nmap"])
        self.client.post(url, {"reason": "wrong_info", "details": "Versie is verouderd."})
        self.client.post(url, {"reason": "wrong_info", "details": "Versie is verouderd."})
        self.assertEqual(Report.objects.count(), 1)

    def test_report_requires_csrf(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(make_user("csrf"))
        r = client.post(reverse("catalog:report", args=["nmap"]), {"reason": "other", "details": "zonder token"})
        self.assertEqual(r.status_code, 403)


class RatingTests(BaseTest):
    def test_rate_and_update(self):
        self.client.force_login(make_user("rater"))
        url = reverse("catalog:rate", args=["nmap"])
        self.client.post(url, {"score": 4})
        self.client.post(url, {"score": 5, "comment": "Onmisbaar"})
        self.assertEqual(Tool.objects.get(slug="nmap").ratings.get().score, 5)
        self.client.post(url, {"score": 9})
        self.assertEqual(Tool.objects.get(slug="nmap").ratings.get().score, 5)
