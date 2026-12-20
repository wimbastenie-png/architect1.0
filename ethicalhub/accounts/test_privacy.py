import json
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from io import StringIO

from catalog.models import OutboundClick, Rating, Report, Tool
from core import retention
from learning.models import PathStep, StepProgress
from moderation.models import DigestLog, Notification

from .models import RecoveryCode, TermsAcceptance, TwoFactorDevice
from .test_security import PW, code_for, enable_2fa, make


class PrivacyBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalog", verbosity=0)

    def setUp(self):
        cache.clear()
        self.tool = Tool.objects.visible().first()
        self.user = make("alice", email="alice@example.org")

    def age(self, qs, field, days):
        qs.update(**{field: timezone.now() - timedelta(days=days)})

    def click(self, user=None):
        return OutboundClick.objects.create(tool=self.tool, user=user, kind="source", ip_hash="h" * 32, user_agent="UA")


class RetentionTests(PrivacyBase):
    def test_old_clicks_deleted_recent_kept(self):
        old, new = self.click(), self.click()
        self.age(OutboundClick.objects.filter(pk=old.pk), "created_at", settings.RETENTION_DAYS["outbound_clicks"] + 1)
        self.age(OutboundClick.objects.filter(pk=new.pk), "created_at", settings.RETENTION_DAYS["outbound_clicks"] - 1)
        counts = retention.purge()
        self.assertEqual(counts["outbound_clicks"], 1)
        self.assertEqual(list(OutboundClick.objects.values_list("pk", flat=True)), [new.pk])

    def test_terms_ip_hash_cleared_but_acceptance_kept(self):
        acc = TermsAcceptance.objects.get(user=self.user)
        self.assertTrue(acc.ip_hash)
        self.age(TermsAcceptance.objects.filter(pk=acc.pk), "accepted_at", 366)
        self.assertEqual(retention.purge()["terms_ip_hash"], 1)
        acc.refresh_from_db()
        self.assertEqual(acc.ip_hash, "")
        self.assertEqual(acc.version, settings.TERMS_VERSION)
        self.assertEqual(retention.purge()["terms_ip_hash"], 0)  # Idempotent.

    def test_notifications_by_read_state(self):
        read = Notification.objects.create(user=self.user, message="a", read_at=timezone.now())
        unread = Notification.objects.create(user=self.user, message="b")
        self.age(Notification.objects.all(), "created_at", 200)
        counts = retention.purge()
        self.assertEqual((counts["read_notifications"], counts["unread_notifications"]), (1, 0))
        self.assertFalse(Notification.objects.filter(pk=read.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=unread.pk).exists())
        self.age(Notification.objects.all(), "created_at", 400)
        self.assertEqual(retention.purge()["unread_notifications"], 1)

    def test_used_recovery_codes_and_unfinished_2fa(self):
        enable_2fa(self.user)
        RecoveryCode.objects.filter(pk=RecoveryCode.objects.filter(user=self.user).first().pk).update(
            used_at=timezone.now() - timedelta(days=31))
        bob = make("bob")
        TwoFactorDevice.objects.create(user=bob, secret="X", confirmed=False)
        self.age(TwoFactorDevice.objects.all(), "created_at", 2)
        counts = retention.purge()
        self.assertEqual(counts["used_recovery_codes"], 1)
        self.assertEqual(RecoveryCode.objects.filter(user=self.user).count(), 9)
        self.assertEqual(counts["unconfirmed_2fa"], 1)
        self.assertTrue(TwoFactorDevice.objects.filter(user=self.user, confirmed=True).exists())

    def test_digest_logs(self):
        DigestLog.objects.create(signature="s")
        self.age(DigestLog.objects.all(), "sent_at", 91)
        self.assertEqual(retention.purge()["digest_logs"], 1)

    def test_dry_run_changes_nothing(self):
        self.click()
        self.age(OutboundClick.objects.all(), "created_at", 365)
        self.assertEqual(retention.purge(dry_run=True)["outbound_clicks"], 1)
        self.assertEqual(OutboundClick.objects.count(), 1)

    def test_command_output(self):
        out = StringIO()
        call_command("purge_data", "--dry-run", stdout=out)
        self.assertIn("[dry-run] Kliklog", out.getvalue())
        self.assertIn("> 90 dagen", out.getvalue())

    def test_every_rule_has_a_setting(self):
        self.assertEqual({r.key for r in retention.RULES}, set(settings.RETENTION_DAYS))


class PrivacyPageTests(PrivacyBase):
    def test_renders_retention_from_settings(self):
        days = dict(settings.RETENTION_DAYS, outbound_clicks=42)
        with override_settings(RETENTION_DAYS=days):
            resp = self.client.get(reverse("core:privacy"))
        self.assertContains(resp, "42 dagen")
        self.assertContains(resp, "Kliklog naar externe bronnen")
        self.assertContains(resp, "In te vullen: naam")

    @override_settings(CONTROLLER_NAME="Voorbeeld vzw", CONTROLLER_ADDRESS="Straat 1, 1000 Brussel")
    def test_controller_shown_when_configured(self):
        resp = self.client.get(reverse("core:privacy"))
        self.assertContains(resp, "Voorbeeld vzw, Straat 1, 1000 Brussel")
        self.assertNotContains(resp, "In te vullen: naam")

    def test_linked_from_footer_and_signup(self):
        self.assertContains(self.client.get(reverse("accounts:signup")), reverse("core:privacy"), count=2)


class ExportTests(PrivacyBase):
    def test_requires_login_and_post(self):
        resp = self.client.post(reverse("accounts:export"))
        self.assertEqual(resp.status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:export")).status_code, 405)

    def test_contains_data_but_no_secrets(self):
        device, codes = enable_2fa(self.user)
        Report.objects.create(tool=self.tool, reporter=self.user, reason="wrong_info", details="Link is verouderd.")
        Rating.objects.create(tool=self.tool, user=self.user, score=4, comment="Handig")
        StepProgress.objects.create(user=self.user, step=PathStep.objects.first())
        self.click(self.user)
        self.client.force_login(self.user)
        resp = self.client.post(reverse("accounts:export"))
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment;", resp["Content-Disposition"])
        body = resp.content.decode()
        data = json.loads(body)
        self.assertEqual(data["account"]["username"], "alice")
        self.assertEqual(data["account"]["email"], "alice@example.org")
        self.assertTrue(data["two_factor"]["enabled"])
        self.assertEqual(data["two_factor"]["unused_recovery_codes"], 10)
        self.assertEqual(data["reports"][0]["details"], "Link is verouderd.")
        self.assertEqual(data["ratings"][0]["score"], 4)
        self.assertEqual(len(data["learning_progress"]), 1)
        self.assertEqual(data["outbound_clicks"][0]["tool"], self.tool.slug)
        self.assertEqual(len(data["terms_acceptances"]), 1)
        for secret in [device.secret, self.user.password, *codes,
                       *RecoveryCode.objects.values_list("code_hash", flat=True)]:
            self.assertNotIn(secret, body)


class EmailChangeTests(PrivacyBase):
    def test_password_required(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse("accounts:change_email"), {"email-email": "x@example.org", "email-password": "fout"})
        self.assertContains(resp, "Wachtwoord onjuist.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "alice@example.org")

    def test_change_and_remove(self):
        self.client.force_login(self.user)
        self.client.post(reverse("accounts:change_email"), {"email-email": "nieuw@example.org", "email-password": PW})
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "nieuw@example.org")
        self.assertTrue(Notification.objects.filter(user=self.user, message__contains="e-mailadres is gewijzigd").exists())
        self.client.post(reverse("accounts:change_email"), {"email-email": "", "email-password": PW})
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "")


class DeletionTests(PrivacyBase):
    def post_delete(self, **extra):
        data = {"delete-password": PW, "delete-confirm": "on"}
        data.update({f"delete-{k}": v for k, v in extra.items()})
        return self.client.post(reverse("accounts:delete_account"), data)

    def test_wrong_password_or_missing_confirmation(self):
        self.client.force_login(self.user)
        self.assertContains(self.post_delete(password="fout"), "Wachtwoord onjuist.")
        resp = self.client.post(reverse("accounts:delete_account"), {"delete-password": PW})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(User.objects.get(pk=self.user.pk).is_active)

    def test_code_required_with_2fa(self):
        device, _ = enable_2fa(self.user)
        self.client.force_login(self.user)
        self.assertContains(self.post_delete(code="000000"), "Geef een geldige code.")
        self.assertTrue(User.objects.get(pk=self.user.pk).is_active)
        self.post_delete(code=code_for(device))
        self.assertFalse(User.objects.get(pk=self.user.pk).is_active)

    @override_settings(REQUIRE_2FA_FOR_MODERATORS=False)
    def test_superuser_cannot_delete_self(self):
        admin = User.objects.create_superuser("root", password=PW)
        self.client.force_login(admin)
        self.post_delete()
        self.assertTrue(User.objects.get(pk=admin.pk).is_active)

    def test_anonymises_and_keeps_evidence(self):
        enable_2fa(self.user)
        TwoFactorDevice.objects.filter(user=self.user).delete()  # Delete flow without 2FA here.
        report = Report.objects.create(tool=self.tool, reporter=self.user, reason="wrong_info", details="x" * 20)
        Tool.objects.filter(pk=self.tool.pk).update(submitted_by=self.user)
        Rating.objects.create(tool=self.tool, user=self.user, score=5)
        StepProgress.objects.create(user=self.user, step=PathStep.objects.first())
        Notification.objects.create(user=self.user, message="hoi")
        click = self.click(self.user)
        self.client.force_login(self.user)
        resp = self.post_delete()
        self.assertRedirects(resp, reverse("core:home"))

        user = User.objects.get(pk=self.user.pk)
        self.assertEqual(user.username, f"verwijderd-{user.pk}")
        self.assertEqual(user.email, "")
        self.assertFalse(user.is_active)
        self.assertFalse(user.has_usable_password())
        self.assertFalse(Rating.objects.filter(user=user).exists())
        self.assertFalse(StepProgress.objects.filter(user=user).exists())
        self.assertFalse(Notification.objects.filter(user=user).exists())
        self.assertFalse(RecoveryCode.objects.filter(user=user).exists())
        click.refresh_from_db()
        self.assertIsNone(click.user)
        self.assertTrue(Report.objects.filter(pk=report.pk, reporter=user).exists())
        self.assertEqual(Tool.objects.get(pk=self.tool.pk).submitted_by, user)
        # Logged out, and the old credentials no longer work.
        self.assertEqual(self.client.get(reverse("accounts:dashboard")).status_code, 302)
        self.assertFalse(self.client.login(username="alice", password=PW))

    def test_deleted_prefix_reserved_at_signup(self):
        resp = self.client.post(reverse("accounts:signup"), {
            "username": "Verwijderd-99", "password1": PW, "password2": PW,
            "accept_terms": "on", "confirm_authorization": "on", "confirm_age": "on",
        })
        self.assertContains(resp, "niet toegestaan")
        self.assertFalse(User.objects.filter(username__iexact="verwijderd-99").exists())

    def test_page_renders(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("accounts:my_data"))
        self.assertContains(resp, "Download mijn gegevens")
        self.assertNotContains(resp, "delete-code")  # No 2FA: no code field.
        enable_2fa(self.user)
        self.assertContains(self.client.get(reverse("accounts:my_data")), "delete-code")
