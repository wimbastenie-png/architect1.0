import logging
import time

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_http_methods

from core.ratelimit import rate_limit

from . import twofactor
from .decorators import safe_next
from .forms import AcceptTermsForm, SignupForm
from moderation.reputation import TIER_LABELS, daily_submission_cap
from moderation.services import appeal_block_reason, last_appealable_action

from .models import Profile, record_acceptance

logger = logging.getLogger("security")


@require_http_methods(["GET", "POST"])
@rate_limit("signup")
def signup(request):
    if request.user.is_authenticated:
        return redirect("catalog:tool_list")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        Profile.objects.create(user=user)
        record_acceptance(user, request, confirmed_authorization=form.cleaned_data["confirm_authorization"])
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        logger.info("signup user=%s", user.pk)
        messages.success(request, "Welkom! Je account is aangemaakt.")
        return redirect("catalog:tool_list")
    return render(request, "accounts/signup.html", {"form": form})


@method_decorator(rate_limit("login"), name="dispatch")
class RateLimitedLoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        if twofactor.is_enabled(user):
            # Password OK, but no session yet: the code step logs the user in.
            self.request.session[twofactor.SESSION_PENDING] = {
                "uid": user.pk, "ts": int(time.time()), "backend": user.backend,
                "next": self.get_success_url(), "attempts": 0,
            }
            return redirect("accounts:2fa_verify")
        return super().form_valid(form)

    def form_invalid(self, form):
        logger.info("login_failed username=%r", self.request.POST.get("username", "")[:30])
        return super().form_invalid(form)


@login_required
@require_http_methods(["GET", "POST"])
def accept_terms(request):
    form = AcceptTermsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        record_acceptance(request.user, request, confirmed_authorization=True)
        messages.success(request, "Bedankt, je akkoord is geregistreerd.")
        return redirect(safe_next(request, "catalog:tool_list"))
    return render(request, "accounts/accept_terms.html", {"form": form, "next": safe_next(request, "")})


@login_required
def dashboard(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    submissions = list(request.user.submitted_tools.select_related("category").order_by("-created_at"))
    for t in submissions:
        action = last_appealable_action(t) if (t.status == t.Status.REJECTED or t.is_hidden) else None
        t.decision_note = action.note if action else ""
        t.can_appeal = not appeal_block_reason(t, request.user)
    reports = request.user.reports.select_related("tool").order_by("-created_at")[:20]
    appeals = request.user.appeals.select_related("tool")[:20]
    return render(request, "accounts/dashboard.html", {
        "profile": profile, "submissions": submissions, "reports": reports, "appeals": appeals,
        "tier_label": TIER_LABELS[profile.tier], "submission_cap": daily_submission_cap(profile),
    })
