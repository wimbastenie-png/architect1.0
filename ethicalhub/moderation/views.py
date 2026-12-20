from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from accounts.decorators import terms_required
from catalog.models import Tool
from core.ratelimit import rate_limit

from . import services
from .forms import AppealDecisionForm, AppealForm, VoteForm
from .models import Appeal


def _can_review(user) -> bool:
    return user.has_perm("catalog.review_tool") or user.has_perm("catalog.moderate_tool")


@terms_required
def review_queue(request):
    if not _can_review(request.user):
        raise PermissionDenied
    pending = (Tool.objects.filter(status=Tool.Status.PENDING).exclude(submitted_by=request.user)
               .select_related("category", "license").order_by("created_at"))
    my_votes = {v.tool_id: v for v in request.user.review_votes.filter(tool__in=pending)}
    items = [(t, my_votes.get(t.pk)) for t in pending]
    return render(request, "moderation/review_queue.html", {"items": items, "form": VoteForm()})


@terms_required
@require_POST
@rate_limit("vote")
def vote(request, slug):
    if not _can_review(request.user):
        raise PermissionDenied
    tool = get_object_or_404(Tool, slug=slug)
    form = VoteForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Aanbeveling niet opgeslagen: geef een motivering van minstens 10 tekens.")
        return redirect("moderation:review_queue")
    try:
        services.cast_vote(tool=tool, reviewer=request.user, **form.cleaned_data)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, f"Je aanbeveling voor {tool.name} is opgeslagen.")
    return redirect("moderation:review_queue")


@terms_required
@require_http_methods(["GET", "POST"])
@rate_limit("appeal")
def appeal(request, slug):
    tool = get_object_or_404(Tool, slug=slug, submitted_by=request.user)
    blocked = services.appeal_block_reason(tool, request.user)
    if blocked:
        messages.info(request, blocked)
        return redirect("accounts:dashboard")
    form = AppealForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        services.create_appeal(tool=tool, user=request.user, reason=form.cleaned_data["reason"])
        messages.success(request, "Je bezwaar is ingediend. Een andere moderator dan wie de beslissing nam, behandelt het.")
        return redirect("accounts:dashboard")
    action = services.last_appealable_action(tool)
    return render(request, "moderation/appeal.html", {"tool": tool, "form": form, "action": action})


@login_required
@permission_required("catalog.moderate_tool", raise_exception=True)
@require_POST
def decide_appeal(request, pk):
    appeal_obj = get_object_or_404(Appeal, pk=pk, status=Appeal.Status.OPEN)
    form = AppealDecisionForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Geef een toelichting bij je beslissing (minstens 5 tekens).")
        return redirect("catalog:moderation_queue")
    try:
        services.decide_appeal(appeal=appeal_obj, moderator=request.user,
                               uphold=form.cleaned_data["decision"] == "uphold", note=form.cleaned_data["note"])
    except PermissionDenied as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Bezwaar behandeld.")
    return redirect("catalog:moderation_queue")


@login_required
@require_http_methods(["GET", "POST"])
def notifications(request):
    qs = request.user.notifications.all()
    if request.method == "POST":
        qs.filter(read_at__isnull=True).update(read_at=timezone.now())
        return redirect("moderation:notifications")
    return render(request, "moderation/notifications.html", {"items": qs[:100]})
