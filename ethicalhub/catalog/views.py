import logging
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Avg, Count, F
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from accounts.decorators import terms_required
from accounts.models import Profile
from core import ratelimit
from core.ratelimit import rate_limit
from core.utils import request_fingerprint

from learning.models import LearningPath
from moderation.models import Appeal
from moderation.reputation import daily_submission_cap
from moderation.services import vote_tally

from . import services
from .forms import ModerationForm, RatingForm, ReportForm, ReportHandlingForm, SearchForm, ToolSubmissionForm
from .search import search_tools
from .sourcecheck import accept_current_source
from .models import ModerationAction, OutboundClick, Rating, Report, Tool

logger = logging.getLogger("security")


def tool_list(request):
    form = SearchForm(request.GET or None)
    tools = Tool.objects.visible().with_rating().select_related("category", "license").prefetch_related("tags").order_by("name")
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            if ratelimit.hit(request, "search"):
                return render(request, "core/429.html", status=429)
            tools = search_tools(tools, data["q"])
        if data["category"]:
            tools = tools.filter(category=data["category"])
        if data["level"]:
            tools = tools.filter(level=data["level"])
        if data["tag"]:
            tools = tools.filter(tags__slug=data["tag"])
        if data["open_source"]:
            tools = tools.filter(license__is_open_source=True)
        sort = data.get("sort") or ("relevance" if data["q"] else "name")
        if sort == "relevance" and data["q"]:
            tools = tools.order_by("-relevance", "name")
        elif sort == "rating":
            tools = tools.order_by(F("avg_rating").desc(nulls_last=True), "name")
        elif sort == "new":
            tools = tools.order_by("-created_at")
    page = Paginator(tools, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "catalog/tool_list.html", {"form": form, "page": page, "querystring": params.urlencode()})


def _get_tool_for_viewer(request, slug):
    tool = get_object_or_404(Tool.objects.select_related("category", "license", "submitted_by"), slug=slug)
    if tool.is_visible:
        return tool
    user = request.user
    if user.is_authenticated and (user.has_perm("catalog.moderate_tool") or tool.submitted_by_id == user.pk):
        return tool
    # Trusted reviewers may read pending submissions (not rejected or hidden ones) to review them.
    if user.is_authenticated and tool.status == Tool.Status.PENDING and user.has_perm("catalog.review_tool"):
        return tool
    raise Http404


def tool_detail(request, slug):
    tool = _get_tool_for_viewer(request, slug)
    ratings = tool.ratings.select_related("user")
    stats = ratings.aggregate(n=Count("id"), avg=Avg("score"))
    own_rating = None
    if request.user.is_authenticated:
        own_rating = ratings.filter(user=request.user).first()
    return render(request, "catalog/tool_detail.html", {
        "tool": tool,
        "versions": tool.versions.all()[:5],
        "ratings": ratings[:20],
        "avg_rating": stats["avg"],
        "num_ratings": stats["n"],
        "rating_form": RatingForm(instance=own_rating),
        "report_form": ReportForm(),
        "kinds": [(k, label) for k, label in OutboundClick.Kind.choices if tool.link_for(k)],
        "learning_paths": LearningPath.objects.published().filter(steps__tool=tool).distinct(),
    })


@require_http_methods(["GET", "POST"])
@rate_limit("outbound", methods=("GET", "POST"))
def outbound(request, slug, kind):
    """Interstitial + logged redirect. Only URLs stored in the DB are used: no open redirect."""
    tool = get_object_or_404(Tool.objects.visible(), slug=slug)
    if kind not in OutboundClick.Kind.values or not tool.link_for(kind):
        raise Http404
    acked = request.session.get("terms_ack") == settings.TERMS_VERSION
    if request.user.is_authenticated:
        profile, _ = Profile.objects.get_or_create(user=request.user)
        acked = acked or profile.has_current_terms()
    if request.method == "POST" and request.POST.get("ack") == "1":
        request.session["terms_ack"] = settings.TERMS_VERSION
        acked = True
    if not acked:
        return render(request, "catalog/outbound.html", {"tool": tool, "kind": kind, "url": tool.link_for(kind)})
    OutboundClick.objects.create(
        tool=tool,
        user=request.user if request.user.is_authenticated else None,
        kind=kind,
        ip_hash=request_fingerprint(request),
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:200],
    )
    response = HttpResponseRedirect(tool.link_for(kind))
    response["Referrer-Policy"] = "no-referrer"
    return response


@terms_required
@require_http_methods(["GET", "POST"])
@rate_limit("submit")
def submit_tool(request):
    profile = request.user.profile
    min_age = settings.SUBMIT_MIN_ACCOUNT_AGE_HOURS
    if profile.account_age_hours() < min_age:
        messages.warning(request, f"Nieuwe accounts kunnen pas na {min_age} uur tools inzenden. Melden en beoordelen kan wel.")
        return redirect("accounts:dashboard")
    own = Tool.objects.filter(submitted_by=request.user)
    if own.filter(status=Tool.Status.PENDING).count() >= 5:
        messages.warning(request, "Je hebt al 5 inzendingen in moderatie. Wacht tot die beoordeeld zijn.")
        return redirect("accounts:dashboard")
    cap = daily_submission_cap(profile)  # Depends on reputation tier.
    if own.filter(created_at__gte=timezone.now() - timedelta(hours=24)).count() >= cap:
        messages.warning(request, f"Je kunt maximaal {cap} tool{'s' if cap != 1 else ''} per 24 uur inzenden.")
        return redirect("accounts:dashboard")
    form = ToolSubmissionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        tags = data.pop("tags")
        tool = services.create_submission(user=request.user, data=data, tag_names=tags)
        messages.success(request, "Bedankt! Je inzending staat in de moderatiewachtrij en is nog niet publiek zichtbaar.")
        return redirect(tool.get_absolute_url())
    return render(request, "catalog/submit.html", {"form": form})


@terms_required
@require_POST
@rate_limit("report")
def report_tool(request, slug):
    tool = get_object_or_404(Tool.objects.filter(status=Tool.Status.APPROVED), slug=slug)
    form = ReportForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Melding niet verstuurd: " + " ".join(e for errs in form.errors.values() for e in errs))
        return redirect(tool.get_absolute_url())
    try:
        services.create_report(tool=tool, reporter=request.user, **form.cleaned_data)
    except IntegrityError:
        messages.info(request, "Je hebt al een open melding over deze tool.")
    else:
        messages.success(request, "Bedankt, de moderatoren bekijken je melding.")
    return redirect("catalog:tool_list" if tool.is_hidden else tool.get_absolute_url())


@terms_required
@require_POST
@rate_limit("rate")
def rate_tool(request, slug):
    tool = get_object_or_404(Tool.objects.visible(), slug=slug)
    if tool.submitted_by_id == request.user.pk:
        messages.error(request, "Je kunt je eigen inzending niet beoordelen.")
        return redirect(tool.get_absolute_url())
    instance = Rating.objects.filter(tool=tool, user=request.user).first() or Rating(tool=tool, user=request.user)
    form = RatingForm(request.POST, instance=instance)
    if form.is_valid():
        form.save()
        messages.success(request, "Je beoordeling is opgeslagen.")
    else:
        messages.error(request, "Ongeldige beoordeling.")
    return redirect(tool.get_absolute_url())


# --- Moderation ---------------------------------------------------------------

@login_required
@permission_required("catalog.moderate_tool", raise_exception=True)
def moderation_queue(request):
    pending = Tool.objects.filter(status=Tool.Status.PENDING).select_related("category", "submitted_by__profile")
    # Flagged submissions first, then oldest first.
    pending = sorted(pending, key=lambda t: (not t.flag_reasons, t.created_at))
    for t in pending:
        t.tally = vote_tally(t)
    appeals = Appeal.objects.filter(status=Appeal.Status.OPEN).select_related("tool", "user__profile").order_by("created_at")
    open_reports = (
        Report.objects.filter(status=Report.Status.OPEN).select_related("tool", "reporter").order_by("tool__name", "-created_at")
    )
    hidden = Tool.objects.filter(is_hidden=True, status=Tool.Status.APPROVED)
    source_review = Tool.objects.filter(source_review_needed=True).exclude(status=Tool.Status.REJECTED)
    since = timezone.now() - timedelta(hours=24)
    top_clicks = (
        OutboundClick.objects.filter(created_at__gte=since).values("ip_hash").annotate(n=Count("id")).order_by("-n")[:10]
    )
    return render(request, "moderation/queue.html", {
        "pending": pending,
        "open_reports": open_reports,
        "hidden": hidden,
        "source_review": source_review,
        "appeals": appeals,
        "recent_actions": ModerationAction.objects.select_related("tool", "actor")[:25],
        "top_clicks": top_clicks,
    })


@login_required
@permission_required("catalog.moderate_tool", raise_exception=True)
@require_POST
def moderate_tool(request, slug):
    tool = get_object_or_404(Tool, slug=slug)
    form = ModerationForm(request.POST)
    if form.is_valid():
        action = form.cleaned_data["action"]
        if tool.submitted_by_id == request.user.pk and action in ("approve", "source_ok"):
            messages.error(request, "Vier-ogenprincipe: je kunt je eigen inzending niet goedkeuren.")
        elif action == "source_ok":
            accept_current_source(tool, request.user, form.cleaned_data["note"])
            messages.success(request, f"{tool.name}: bron als akkoord gemarkeerd.")
        else:
            services.moderate_tool(tool=tool, moderator=request.user, **form.cleaned_data)
            messages.success(request, f"{tool.name}: {form.cleaned_data['action']} uitgevoerd.")
    return redirect("catalog:moderation_queue")


@login_required
@permission_required("catalog.moderate_tool", raise_exception=True)
@require_POST
def handle_report(request, pk):
    report = get_object_or_404(Report, pk=pk, status=Report.Status.OPEN)
    form = ReportHandlingForm(request.POST)
    if form.is_valid():
        services.handle_report(report=report, moderator=request.user,
                               resolve=form.cleaned_data["decision"] == "resolve", note=form.cleaned_data["note"])
        messages.success(request, "Melding verwerkt.")
    return redirect("catalog:moderation_queue")
