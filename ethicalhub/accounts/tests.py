from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Profile, TermsAcceptance

VALID = {
    "username": "tester",
    "password1": "Zeer-sterk-wachtwoord-42!",
    "password2": "Zeer-sterk-wachtwoord-42!",
    "accept_terms": "on",
    "confirm_authorization": "on",
    "confirm_age": "on",
}


class SignupTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_signup_records_terms_acceptance(self):
        r = self.client.post(reverse("accounts:signup"), VALID)
        self.assertRedirects(r, reverse("catalog:tool_list"), fetch_redirect_response=False)
        user = User.objects.get(username="tester")
        self.assertTrue(user.password.startswith("argon2"))
        self.assertTrue(user.profile.has_current_terms())
        acc = TermsAcceptance.objects.get(user=user)
        self.assertTrue(acc.confirmed_authorization)
        self.assertNotEqual(acc.ip_hash, "127.0.0.1")

    def test_signup_without_consent_fails(self):
        for missing in ("accept_terms", "confirm_authorization", "confirm_age"):
            data = {k: v for k, v in VALID.items() if k != missing}
            self.client.post(reverse("accounts:signup"), data)
        self.assertFalse(User.objects.exists())

    def test_weak_password_and_honeypot(self):
        self.client.post(reverse("accounts:signup"), {**VALID, "password1": "12345678", "password2": "12345678"})
        self.client.post(reverse("accounts:signup"), {**VALID, "website": "http://spam"})
        self.assertFalse(User.objects.exists())

    @override_settings(TERMS_VERSION="2099-v2")
    def test_new_terms_version_requires_reacceptance(self):
        user = User.objects.create_user("old", password=VALID["password1"])
        Profile.objects.create(user=user, terms_version="2026-12-v1")
        self.client.force_login(user)
        r = self.client.get(reverse("catalog:submit"))
        self.assertIn(reverse("accounts:accept_terms"), r["Location"])
        self.client.post(reverse("accounts:accept_terms") + "?next=/tools/inzenden/",
                         {"accept_terms": "on", "confirm_authorization": "on", "next": "/tools/inzenden/"})
        self.assertEqual(Profile.objects.get(user=user).terms_version, "2099-v2")

    def test_accept_terms_rejects_open_redirect(self):
        user = User.objects.create_user("redir", password=VALID["password1"])
        Profile.objects.create(user=user)
        self.client.force_login(user)
        r = self.client.post(reverse("accounts:accept_terms"),
                             {"accept_terms": "on", "confirm_authorization": "on", "next": "https://evil.example/"})
        self.assertEqual(r["Location"], reverse("catalog:tool_list"))

    def test_login_rate_limited(self):
        User.objects.create_user("victim", password=VALID["password1"])
        codes = [self.client.post(reverse("accounts:login"), {"username": "victim", "password": "fout"}).status_code for _ in range(11)]
        self.assertEqual(codes[-1], 429)
