import functools
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Profile


def terms_required(view):
    """Require login, acceptance of the CURRENT terms version, and an unrestricted account."""

    @login_required
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        if profile.is_restricted:
            raise PermissionDenied("Account beperkt door moderatie.")
        if not profile.has_current_terms():
            messages.info(request, "Accepteer eerst de (bijgewerkte) gebruiksvoorwaarden.")
            return redirect(f"{reverse('accounts:accept_terms')}?{urlencode({'next': request.get_full_path()})}")
        return view(request, *args, **kwargs)

    return wrapper


def safe_next(request, default: str) -> str:
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return default
