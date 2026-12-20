from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse


class HealthTests(TestCase):
    def test_ok(self):
        resp = self.client.get(reverse("core:healthz"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok", "database": True, "cache": True})
        self.assertIn("no-cache", resp["Cache-Control"])

    def test_database_failure_is_503_without_details(self):
        with mock.patch("core.health.connection.cursor", side_effect=RuntimeError("secret dsn")), \
                self.assertLogs("security", "ERROR"):
            resp = self.client.get(reverse("core:healthz"))
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()["database"], False)
        self.assertNotIn("secret", resp.content.decode())

    def test_get_only(self):
        self.assertEqual(self.client.post(reverse("core:healthz")).status_code, 405)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_exempt_from_https_redirect(self):
        self.assertEqual(self.client.get(reverse("core:healthz")).status_code, 200)
        self.assertEqual(self.client.get(reverse("core:home")).status_code, 301)

    def test_command(self):
        out = StringIO()
        call_command("healthcheck", stdout=out)
        self.assertIn("database: ok", out.getvalue())
        with mock.patch("core.management.commands.healthcheck.run_checks", return_value={"database": False}), \
                self.assertRaises(SystemExit) as cm:
            call_command("healthcheck", stdout=StringIO())
        self.assertEqual(cm.exception.code, 1)


class OpsSettingsTests(TestCase):
    def test_error_mail_only_without_debug(self):
        from django.conf import settings

        handler = settings.LOGGING["handlers"]["mail_admins"]
        self.assertEqual(handler["filters"], ["require_debug_false"])
        self.assertIn("mail_admins", settings.LOGGING["loggers"]["django.request"]["handlers"])


class PrivacyStatementOpsTests(TestCase):
    @override_settings(BACKUP_KEEP_DAYS=7, SENTRY_DSN="")
    def test_backup_days_and_no_monitoring_by_default(self):
        resp = self.client.get(reverse("core:privacy"))
        self.assertContains(resp, "Back-ups van de database bewaren we 7 dagen")
        self.assertNotContains(resp, "Foutmonitoring")

    @override_settings(SENTRY_DSN="https://public@example.invalid/1")
    def test_monitoring_listed_when_enabled(self):
        self.assertContains(self.client.get(reverse("core:privacy")), "Foutmonitoring")
