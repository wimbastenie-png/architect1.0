"""Two-factor authentication rules (TOTP + recovery codes)."""

import hashlib
import hmac
import logging
import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import totp
from .models import RecoveryCode, TwoFactorDevice

logger = logging.getLogger("security")

RECOVERY_CODE_COUNT = 10
SESSION_VERIFIED = "2fa_verified"
SESSION_PENDING = "2fa_pending"


def is_enabled(user) -> bool:
    return TwoFactorDevice.objects.filter(user=user, confirmed=True).exists()


def is_privileged(user) -> bool:
    """Accounts whose takeover would hurt the platform: staff, superusers, moderators."""
    return bool(user.is_authenticated and (user.is_staff or user.is_superuser or user.has_perm("catalog.moderate_tool")))


def requires_2fa(user) -> bool:
    return settings.REQUIRE_2FA_FOR_MODERATORS and is_privileged(user)


def start_setup(user) -> TwoFactorDevice:
    """Create (or reuse) an unconfirmed device. A confirmed device is never replaced here."""
    device, _ = TwoFactorDevice.objects.get_or_create(user=user, defaults={"secret": totp.generate_secret()})
    return device


def _hash_code(code: str) -> str:
    normalized = code.replace("-", "").replace(" ", "").lower()
    return hmac.new(settings.SECRET_KEY.encode(), normalized.encode(), hashlib.sha256).hexdigest()


@transaction.atomic
def new_recovery_codes(user) -> list[str]:
    RecoveryCode.objects.filter(user=user).delete()
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = secrets.token_hex(5)  # 40 bits each, single use, rate-limited at login.
        codes.append(f"{raw[:5]}-{raw[5:]}")
        RecoveryCode.objects.create(user=user, code_hash=_hash_code(raw))
    return codes


@transaction.atomic
def confirm_setup(user, code: str) -> list[str] | None:
    """Verify the first code from the app. Returns fresh recovery codes, or None if wrong."""
    device = TwoFactorDevice.objects.select_for_update().filter(user=user, confirmed=False).first()
    if device is None:
        return None
    step = totp.verify(device.secret, code, last_step=device.last_used_step)
    if step is None:
        return None
    device.confirmed, device.confirmed_at, device.last_used_step = True, timezone.now(), step
    device.save()
    logger.info("2fa_enabled user=%s", user.pk)
    return new_recovery_codes(user)


@transaction.atomic
def check_code(user, code: str) -> str | None:
    """Verify a login code. Returns 'totp', 'recovery' or None. Consumes what it accepts."""
    device = TwoFactorDevice.objects.select_for_update().filter(user=user, confirmed=True).first()
    if device is None:
        return None
    step = totp.verify(device.secret, code, last_step=device.last_used_step)
    if step is not None:
        device.last_used_step = step
        device.save(update_fields=["last_used_step"])
        return "totp"
    cleaned = (code or "").strip()
    if len(cleaned.replace("-", "")) == 10:
        recovery = RecoveryCode.objects.select_for_update().filter(user=user, used_at__isnull=True, code_hash=_hash_code(cleaned)).first()
        if recovery:
            recovery.used_at = timezone.now()
            recovery.save(update_fields=["used_at"])
            logger.warning("2fa_recovery_code_used user=%s", user.pk)
            return "recovery"
    return None


def remaining_recovery_codes(user) -> int:
    return RecoveryCode.objects.filter(user=user, used_at__isnull=True).count()


@transaction.atomic
def disable(user) -> None:
    TwoFactorDevice.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()
    logger.warning("2fa_disabled user=%s", user.pk)


def qr_svg_data_uri(uri: str) -> str:
    """Inline SVG QR code as a data: URI (allowed by our CSP's img-src)."""
    import base64

    import qrcode
    import qrcode.image.svg

    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    return "data:image/svg+xml;base64," + base64.b64encode(img.to_string()).decode()
