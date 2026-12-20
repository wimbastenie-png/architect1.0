import time
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from . import totp, twofactor
from .models import Profile, RecoveryCode, TwoFactorDevice, record_acceptance
from .validators import PwnedPasswordValidator

PW = "Zeer-sterk-wachtwoord-42!"


def make(name, *, moderator=False, email=""):
    user = User.objects.create_user(name, password=PW, email=email)
    Profile.objects.create(user=user)

    class R:
        META = {"REMOTE_ADDR": "127.0.0.1"}

    record_acceptance(user, R, confirmed_authorization=True)
    if moderator:
        user.groups.add(Group.objects.get(name="Moderatoren"))
    return user


def enable_2fa(user):
    device = TwoFactorDevice.objects.create(user=user, secret=totp.generate_secret(), confirmed=True)
    return device, twofactor.new_recovery_codes(user)


def code_for(device, offset_steps=0):
    return totp.hotp(totp._key(device.secret), totp.current_step() + offset_steps)


class TotpTests(TestCase):
    def test_rfc6238_vectors(self):
        key = b"12345678901234567890"
        for t, expected in [(59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
                            (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130")]:
            self.assertEqual(totp.hotp(key, t // 30, digits=8), expected)

    def test_verify_drift_and_replay(self):
        secret = totp.generate_secret()
        now = 1_700_000_000
        code = totp.hotp(totp._key(secret), now // 30 - 1)
        step = totp.verify(secret, code, now=now)
        self.assertEqual(step, now // 30 - 1)
        self.assertIsNone(totp.verify(secret, code, last_step=step, now=now))  # Replay refused.
        self.assertIsNone(totp.verify(secret, totp.hotp(totp._key(secret), now // 30 - 3), now=now))  # Too old.
        for bad in ["", "abcdef", "12345", "1234567"]:
            self.assertIsNone(totp.verify(secret, bad, now=now))

    def test_provisioning_uri(self):
        uri = totp.provisioning_uri("ABC", "alice", "EthicalHub")
        self.assertTrue(uri.startswith("otpauth://totp/EthicalHub%3Aalice?secret=ABC"))


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalog", verbosity=0)

    def setUp(self):
        cache.clear()

    def password_step(self, username, next_url=""):
        data = {"username": username, "password": PW}
        if next_url:
            data["next"] = next_url
        return self.client.post(reverse("accounts:login"), data)

    def logged_in(self):
        return "_auth_user_id" in self.client.session


class TwoStepLoginTests(Base):
    def test_without_2fa_logs_in_directly(self):
        make("plain")
        self.password_step("plain")
        self.assertTrue(self.logged_in())

    def test_password_alone_is_not_enough(self):
        device, _ = enable_2fa(make("alice"))
        r = self.password_step("alice", next_url="/tools/")
        self.assertRedirects(r, reverse("accounts:2fa_verify"))
        self.assertFalse(self.logged_in())
        self.client.post(reverse("accounts:2fa_verify"), {"code": "000000"})
        self.assertFalse(self.logged_in())
        r = self.client.post(reverse("accounts:2fa_verify"), {"code": code_for(device)})
        self.assertRedirects(r, "/tools/")
        self.assertTrue(self.logged_in())
        self.assertTrue(self.client.session[twofactor.SESSION_VERIFIED])

    def test_code_cannot_be_replayed(self):
        device, _ = enable_2fa(make("alice"))
        code = code_for(device)
        self.password_step("alice")
        self.client.post(reverse("accounts:2fa_verify"), {"code": code})
        self.client.logout()
        self.password_step("alice")
        self.client.post(reverse("accounts:2fa_verify"), {"code": code})
        self.assertFalse(self.logged_in())

    def test_too_many_wrong_codes_restart_login(self):
        device, _ = enable_2fa(make("alice"))
        self.password_step("alice")
        for _ in range(5):
            self.client.post(reverse("accounts:2fa_verify"), {"code": "111111"})
        r = self.client.post(reverse("accounts:2fa_verify"), {"code": code_for(device)})
        self.assertRedirects(r, reverse("accounts:login"), fetch_redirect_response=False)
        self.assertFalse(self.logged_in())

    def test_pending_login_expires(self):
        device, _ = enable_2fa(make("alice"))
        self.password_step("alice")
        with mock.patch("accounts.security_views.time.time", return_value=time.time() + 600):
            self.client.post(reverse("accounts:2fa_verify"), {"code": code_for(device)})
        self.assertFalse(self.logged_in())

    def test_verify_without_password_step(self):
        r = self.client.post(reverse("accounts:2fa_verify"), {"code": "123456"})
        self.assertRedirects(r, reverse("accounts:login"), fetch_redirect_response=False)

    def test_recovery_code_works_once(self):
        user = make("alice")
        _, codes = enable_2fa(user)
        self.password_step("alice")
        self.client.post(reverse("accounts:2fa_verify"), {"code": codes[0]})
        self.assertTrue(self.logged_in())
        self.assertEqual(twofactor.remaining_recovery_codes(user), 9)
        self.assertTrue(user.notifications.filter(message__contains="herstelcode").exists())
        self.client.logout()
        self.password_step("alice")
        self.client.post(reverse("accounts:2fa_verify"), {"code": codes[0]})
        self.assertFalse(self.logged_in())

    def test_recovery_codes_are_stored_hashed(self):
        user = make("alice")
        _, codes = enable_2fa(user)
        stored = set(RecoveryCode.objects.filter(user=user).values_list("code_hash", flat=True))
        self.assertFalse(any(c.replace("-", "") in h for c in codes for h in stored))


class SetupTests(Base):
    def test_setup_flow(self):
        user = make("alice")
        self.client.force_login(user)
        r = self.client.get(reverse("accounts:2fa_setup"))
        self.assertContains(r, "data:image/svg+xml;base64,")
        device = TwoFactorDevice.objects.get(user=user)
        self.assertFalse(device.confirmed)
        self.client.post(reverse("accounts:2fa_setup"), {"code": "000000"})
        self.assertFalse(twofactor.is_enabled(user))
        r = self.client.post(reverse("accounts:2fa_setup"), {"code": code_for(device)})
        self.assertContains(r, "Bewaar deze herstelcodes")
        self.assertTrue(twofactor.is_enabled(user))
        self.assertEqual(RecoveryCode.objects.filter(user=user).count(), 10)
        self.assertTrue(user.notifications.filter(message__contains="ingeschakeld").exists())
        # Visiting setup again does not replace the confirmed secret.
        secret = TwoFactorDevice.objects.get(user=user).secret
        self.assertRedirects(self.client.get(reverse("accounts:2fa_setup")), reverse("accounts:security"))
        self.assertEqual(TwoFactorDevice.objects.get(user=user).secret, secret)

    def test_disable_requires_password_and_code(self):
        user = make("alice")
        device, _ = enable_2fa(user)
        self.client.force_login(user)
        self.client.post(reverse("accounts:2fa_disable"), {"password": "fout", "code": code_for(device)})
        self.assertTrue(twofactor.is_enabled(user))
        self.client.post(reverse("accounts:2fa_disable"), {"password": PW, "code": "000000"})
        self.assertTrue(twofactor.is_enabled(user))
        self.client.post(reverse("accounts:2fa_disable"), {"password": PW, "code": code_for(device)})
        self.assertFalse(twofactor.is_enabled(user))
        self.assertFalse(RecoveryCode.objects.filter(user=user).exists())

    @override_settings(REQUIRE_2FA_FOR_MODERATORS=True)
    def test_moderator_cannot_disable(self):
        mod = make("mod", moderator=True)
        device, _ = enable_2fa(mod)
        self.password_step("mod")
        self.client.post(reverse("accounts:2fa_verify"), {"code": code_for(device)})
        self.client.post(reverse("accounts:2fa_disable"), {"password": PW, "code": code_for(device, 1)})
        self.assertTrue(twofactor.is_enabled(mod))

    def test_regenerate_needs_app_code(self):
        user = make("alice")
        device, old = enable_2fa(user)
        self.client.force_login(user)
        self.client.post(reverse("accounts:2fa_regenerate"), {"code": old[0]})  # Recovery code not accepted here.
        self.assertTrue(twofactor.check_code(user, old[1]))
        r = self.client.post(reverse("accounts:2fa_regenerate"), {"code": code_for(device)})
        self.assertContains(r, "de vorige codes werken niet meer")
        self.assertIsNone(twofactor.check_code(user, old[2]))


@override_settings(REQUIRE_2FA_FOR_MODERATORS=True)
class EnforcementTests(Base):
    def test_moderator_without_2fa_is_sent_to_setup(self):
        self.client.force_login(make("mod", moderator=True))
        self.assertRedirects(self.client.get(reverse("catalog:moderation_queue")), reverse("accounts:2fa_setup"))
        self.assertEqual(self.client.get(reverse("accounts:2fa_setup")).status_code, 200)

    def test_session_without_2fa_is_logged_out(self):
        mod = make("mod", moderator=True)
        enable_2fa(mod)
        self.client.force_login(mod)  # Simulates a session that never passed the code step.
        r = self.client.get(reverse("catalog:moderation_queue"))
        self.assertTrue(r["Location"].startswith(reverse("accounts:login")))
        self.assertFalse(self.logged_in())

    def test_verified_moderator_gets_through(self):
        mod = make("mod", moderator=True)
        device, _ = enable_2fa(mod)
        self.password_step("mod")
        self.client.post(reverse("accounts:2fa_verify"), {"code": code_for(device)})
        self.assertEqual(self.client.get(reverse("catalog:moderation_queue")).status_code, 200)

    def test_staff_and_regular_users(self):
        self.client.force_login(User.objects.create_user("staff", password=PW, is_staff=True))
        self.assertRedirects(self.client.get(reverse("catalog:tool_list")), reverse("accounts:2fa_setup"))
        self.client.force_login(make("regular"))
        self.assertEqual(self.client.get(reverse("catalog:tool_list")).status_code, 200)

    def test_admin_login_uses_our_login(self):
        from django.conf import settings

        r = self.client.get(f"/{settings.ADMIN_URL_PATH}login/")
        self.assertTrue(r["Location"].startswith(reverse("accounts:login")))


class PasswordTests(Base):
    def test_reset_flow_and_no_auto_login(self):
        user = make("alice", email="alice@example.org")
        r = self.client.post(reverse("accounts:password_reset"), {"email": "alice@example.org"})
        self.assertRedirects(r, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        link = next(line for line in mail.outbox[0].body.splitlines() if "/wachtwoord-herstellen/" in line).strip()
        path = link.split("://", 1)[1].split("/", 1)[1]
        r = self.client.get("/" + path, follow=True)
        new = "Nog-sterker-wachtwoord-77?"
        r = self.client.post(r.redirect_chain[-1][0], {"new_password1": new, "new_password2": new})
        self.assertRedirects(r, reverse("accounts:password_reset_complete"))
        self.assertFalse(self.logged_in())
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))

    def test_unknown_email_looks_the_same(self):
        r = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@example.org"})
        self.assertRedirects(r, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_is_rate_limited(self):
        codes = [self.client.post(reverse("accounts:password_reset"), {"email": "x@example.org"}).status_code for _ in range(6)]
        self.assertEqual(codes[-1], 429)

    def test_password_change_notifies(self):
        user = make("alice")
        self.client.force_login(user)
        new = "Nog-sterker-wachtwoord-77?"
        r = self.client.post(reverse("accounts:password_change"), {"old_password": PW, "new_password1": new, "new_password2": new})
        self.assertRedirects(r, reverse("accounts:security"))
        self.assertTrue(user.notifications.filter(message__contains="wachtwoord is gewijzigd").exists())


class PwnedValidatorTests(TestCase):
    def test_breached_password_rejected_and_only_prefix_sent(self):
        import hashlib

        digest = hashlib.sha1(b"password123").hexdigest().upper()
        body = f"{digest[5:]}:12345\r\n0018A45C4D1DEF81644B54AB7F969B88D65:0"
        with mock.patch("accounts.validators.fetch_range", return_value=body) as fetch:
            with self.assertRaises(ValidationError):
                PwnedPasswordValidator().validate("password123")
        self.assertEqual(fetch.call_args[0][0], digest[:5])

    def test_padding_entries_ignored(self):
        import hashlib

        digest = hashlib.sha1(b"some-unique-passphrase").hexdigest().upper()
        with mock.patch("accounts.validators.fetch_range", return_value=f"{digest[5:]}:0"):
            PwnedPasswordValidator().validate("some-unique-passphrase")

    def test_fail_open_when_unreachable(self):
        import urllib.error

        with mock.patch("accounts.validators.fetch_range", side_effect=urllib.error.URLError("down")):
            PwnedPasswordValidator().validate("anything-goes-here")
