from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from catalog.models import ModerationAction, Report, Tool
from catalog.tests import SUBMISSION, make_user

from .models import Appeal, DigestLog, Notification, ReviewVote
from .reputation import WEIGHTS, recompute


def set_reputation(user, value):
    # Targeted update: saving a cached profile instance would overwrite the terms acceptance.
    Profile.objects.filter(user=user).update(reputation=value)


def make_reviewer(name):
    user = make_user(name)
    user.groups.add(Group.objects.get(name="Reviewers"))
    return user


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalog", verbosity=0)

    def setUp(self):
        cache.clear()

    def submit(self, user, name="SuperRecon"):
        self.client.force_login(user)
        data = {**SUBMISSION, "name": name, "source_url": f"https://github.com/example/{name.lower()}",
                "category": Tool.objects.get(slug="amass").category_id}
        self.client.post(reverse("catalog:submit"), data)
        return Tool.objects.get(name=name)

    def moderate(self, moderator, tool, action, note=""):
        self.client.force_login(moderator)
        return self.client.post(reverse("catalog:moderate_tool", args=[tool.slug]), {"action": action, "note": note})


class ReputationTests(Base):
    def test_score_follows_decisions_and_is_reversible(self):
        alice, mod = make_user("alice"), make_user("mod", moderator=True)
        t1, t2 = self.submit(alice, "ToolOne"), self.submit(alice, "ToolTwo")
        self.moderate(mod, t1, "approve")
        self.moderate(mod, t2, "reject", "Geen officiële bron")
        alice.profile.refresh_from_db()
        self.assertEqual(alice.profile.reputation, WEIGHTS["approved_submission"] + WEIGHTS["rejected_submission"])
        Tool.objects.filter(pk=t2.pk).update(status=Tool.Status.PENDING)  # e.g. after an upheld appeal
        self.assertEqual(recompute(alice), WEIGHTS["approved_submission"])

    def test_report_outcomes_count(self):
        rep, mod = make_user("rep"), make_user("mod", moderator=True)
        self.client.force_login(rep)
        self.client.post(reverse("catalog:report", args=["nmap"]), {"reason": "wrong_info", "details": "Versie klopt niet."})
        report = Report.objects.get()
        self.client.force_login(mod)
        self.client.post(reverse("catalog:handle_report", args=[report.pk]), {"decision": "dismiss", "note": "klopt wel"})
        rep.profile.refresh_from_db()
        self.assertEqual(rep.profile.reputation, WEIGHTS["report_dismissed"])
        self.assertTrue(Notification.objects.filter(user=rep, message__contains="geen actie").exists())

    def test_low_reputation_reports_do_not_auto_hide(self):
        tool = Tool.objects.get(slug="dvwa")
        tool.is_curated = False
        tool.save()
        for i in range(3):
            user = make_user(f"low{i}")
            set_reputation(user, -10)
            self.client.force_login(user)
            self.client.post(reverse("catalog:report", args=[tool.slug]), {"reason": "malware", "details": "Repo bevat een stealer."})
        tool.refresh_from_db()
        self.assertFalse(tool.is_hidden)
        self.assertEqual(tool.reports.count(), 3)

    @override_settings(SUBMISSIONS_PER_DAY=1, TRUSTED_SUBMISSIONS_PER_DAY=3, TRUSTED_REPUTATION=30, TRUSTED_MIN_ACCOUNT_DAYS=30)
    def test_submission_cap_depends_on_tier(self):
        trusted = make_user("trusted")
        trusted.date_joined = timezone.now() - timedelta(days=60)
        trusted.save()
        set_reputation(trusted, 40)
        for i in range(3):
            self.submit(trusted, f"Trusted{i}")
        self.assertEqual(Tool.objects.filter(submitted_by=trusted).count(), 3)
        low = make_user("low")
        set_reputation(low, -10)
        self.submit(low, "LowOne")
        self.client.post(reverse("catalog:submit"), {**SUBMISSION, "name": "LowTwo", "source_url": "https://github.com/example/lowtwo",
                                                     "category": Tool.objects.get(slug="amass").category_id})
        self.assertFalse(Tool.objects.filter(name="LowTwo").exists())

    def test_single_rejection_is_not_low_reputation(self):
        user = make_user("oneoff")
        set_reputation(user, WEIGHTS["rejected_submission"])
        user.refresh_from_db()
        self.assertNotEqual(user.profile.tier, "low")

    def test_dashboard_and_policy_explain_reputation(self):
        self.client.force_login(make_user("dash"))
        self.assertContains(self.client.get(reverse("accounts:dashboard")), "Reputatie")
        self.assertContains(self.client.get(reverse("core:policy")), 'id="reputatie"')


class ReviewerTests(Base):
    def test_only_reviewers_and_moderators_can_review(self):
        self.client.force_login(make_user("plain"))
        self.assertEqual(self.client.get(reverse("moderation:review_queue")).status_code, 403)
        self.client.force_login(make_reviewer("rev"))
        self.assertEqual(self.client.get(reverse("moderation:review_queue")).status_code, 200)

    def test_vote_shown_to_moderator_and_counted_after_decision(self):
        tool = self.submit(make_user("alice"))
        rev, mod = make_reviewer("rev"), make_user("mod", moderator=True)
        self.client.force_login(rev)
        url = reverse("moderation:vote", args=[tool.slug])
        self.client.post(url, {"recommendation": "approve", "note": "Officiële repo, MIT-licentie"})
        self.client.post(url, {"recommendation": "approve", "note": "Nogmaals gecontroleerd, oké"})  # Updates, no duplicate.
        self.assertEqual(ReviewVote.objects.count(), 1)
        self.client.force_login(mod)
        self.assertContains(self.client.get(reverse("catalog:moderation_queue")), "1 × aanbevolen")
        self.moderate(mod, tool, "approve")
        rev.profile.refresh_from_db()
        self.assertEqual(rev.profile.reputation, WEIGHTS["vote_agreed"])

    def test_cannot_vote_on_own_or_decided_submission(self):
        rev = make_reviewer("rev")
        own = self.submit(rev, "OwnTool")
        self.client.force_login(rev)
        self.client.post(reverse("moderation:vote", args=[own.slug]), {"recommendation": "approve", "note": "Mijn eigen tool!"})
        self.client.post(reverse("moderation:vote", args=["nmap"]), {"recommendation": "reject", "note": "Al goedgekeurd"})
        self.assertFalse(ReviewVote.objects.exists())
        self.assertNotContains(self.client.get(reverse("moderation:review_queue")), "OwnTool")

    def test_reviewer_can_open_pending_but_not_rejected_tool(self):
        tool = self.submit(make_user("alice"))
        rev = make_reviewer("rev")
        self.client.force_login(rev)
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 200)
        Tool.objects.filter(pk=tool.pk).update(status=Tool.Status.REJECTED)
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 404)
        self.client.force_login(make_user("plain"))
        Tool.objects.filter(pk=tool.pk).update(status=Tool.Status.PENDING)
        self.assertEqual(self.client.get(tool.get_absolute_url()).status_code, 404)

    def test_vote_requires_motivation(self):
        tool = self.submit(make_user("alice"))
        self.client.force_login(make_reviewer("rev"))
        self.client.post(reverse("moderation:vote", args=[tool.slug]), {"recommendation": "approve", "note": "ok"})
        self.assertFalse(ReviewVote.objects.exists())


class AppealTests(Base):
    def setUp(self):
        super().setUp()
        self.alice = make_user("alice")
        self.mod1 = make_user("mod1", moderator=True)
        self.mod2 = make_user("mod2", moderator=True)
        self.tool = self.submit(self.alice)
        self.moderate(self.mod1, self.tool, "reject", "Link wijst naar een fork")

    def appeal(self, user=None, reason="Dit is de officiële repository; de maintainer bevestigt dit in de README."):
        self.client.force_login(user or self.alice)
        return self.client.post(reverse("moderation:appeal", args=[self.tool.slug]), {"reason": reason})

    def decide(self, moderator, decision="uphold", note="Klopt, officiële bron"):
        self.client.force_login(moderator)
        return self.client.post(reverse("moderation:decide_appeal", args=[Appeal.objects.get().pk]), {"decision": decision, "note": note})

    def test_submitter_is_notified_with_reason_and_can_appeal(self):
        note = Notification.objects.get(user=self.alice)
        self.assertIn("Link wijst naar een fork", note.message)
        self.client.force_login(self.alice)
        self.assertContains(self.client.get(reverse("accounts:dashboard")), "Bezwaar maken")
        self.appeal()
        appeal = Appeal.objects.get()
        self.assertIn("fork", appeal.decision)

    def test_only_submitter_and_once_per_decision(self):
        self.client.force_login(make_user("other"))
        r = self.client.post(reverse("moderation:appeal", args=[self.tool.slug]), {"reason": "x" * 40})
        self.assertEqual(r.status_code, 404)
        self.appeal()
        self.decide(self.mod2, "deny", "Blijft een fork")
        self.appeal()
        self.assertEqual(Appeal.objects.count(), 1)  # Same decision: no second appeal.

    def test_four_eyes_original_moderator_cannot_decide(self):
        self.appeal()
        self.decide(self.mod1)
        self.assertEqual(Appeal.objects.get().status, Appeal.Status.OPEN)

    def test_upheld_appeal_returns_tool_to_queue_and_restores_reputation(self):
        self.appeal()
        self.decide(self.mod2)
        self.tool.refresh_from_db()
        self.assertEqual(self.tool.status, Tool.Status.PENDING)
        self.assertEqual(Appeal.objects.get().status, Appeal.Status.UPHELD)
        self.alice.profile.refresh_from_db()
        self.assertEqual(self.alice.profile.reputation, 0)
        self.assertTrue(ModerationAction.objects.filter(tool=self.tool, action="appeal_upheld").exists())
        self.assertTrue(Notification.objects.filter(user=self.alice, message__contains="gegrond").exists())

    def test_appeal_against_hidden_tool_restores_it(self):
        self.moderate(self.mod2, self.tool, "approve")
        self.moderate(self.mod2, self.tool, "hide", "Twijfel over licentie")
        self.appeal()
        self.decide(self.mod1)
        self.tool.refresh_from_db()
        self.assertFalse(self.tool.is_hidden)

    def test_short_reason_rejected(self):
        self.appeal(reason="te kort")
        self.assertFalse(Appeal.objects.exists())


class NotificationTests(Base):
    def test_unread_badge_and_mark_read(self):
        user = make_user("n")
        Notification.objects.create(user=user, message="Test", url="/tools/nmap/")
        self.client.force_login(user)
        r = self.client.get(reverse("moderation:notifications"))
        self.assertContains(r, 'href="/tools/nmap/"')
        self.client.post(reverse("moderation:notifications"))
        self.assertFalse(user.notifications.filter(read_at__isnull=True).exists())

    def test_notifications_are_private(self):
        Notification.objects.create(user=make_user("a"), message="Geheim bericht")
        self.client.force_login(make_user("b"))
        self.assertNotContains(self.client.get(reverse("moderation:notifications")), "Geheim bericht")

    def test_external_urls_refused(self):
        from .services import notify

        with self.assertRaises(ValueError):
            notify(make_user("x"), "hi", "https://evil.example/")


class DigestTests(Base):
    def test_digest_sent_once_until_something_changes(self):
        mod = make_user("mod", moderator=True)
        mod.email = "mod@example.org"
        mod.save()
        call_command("notify_moderators", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 0)  # Nothing open.
        self.submit(make_user("alice"))
        call_command("notify_moderators", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Inzendingen in de wachtrij: 1", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["mod@example.org"])
        call_command("notify_moderators", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 1)  # Unchanged: not sent again.
        self.submit(make_user("bob"), "Another")
        call_command("notify_moderators", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(DigestLog.objects.count(), 2)

    def test_dry_run_sends_nothing(self):
        self.submit(make_user("alice"))
        out = StringIO()
        call_command("notify_moderators", "--dry-run", stdout=out)
        self.assertIn("dry-run", out.getvalue())
        self.assertEqual(len(mail.outbox), 0)
