from django.conf import settings
from django.shortcuts import render

from catalog.models import Category, Tool
from learning.models import LearningPath
from moderation.reputation import WEIGHTS

from .policy import REFUSED_CATEGORIES
from .retention import RULES


def home(request):
    categories = Category.objects.all()
    beginner_tools = Tool.objects.visible().filter(level=Tool.Level.BEGINNER).select_related("category")[:6]
    paths = LearningPath.objects.published()[:3]
    return render(request, "core/home.html", {"categories": categories, "beginner_tools": beginner_tools, "paths": paths})


def terms(request):
    return render(request, "core/terms.html")


def policy(request):
    return render(request, "core/policy.html", {
        "refused": REFUSED_CATEGORIES, "weights": WEIGHTS,
        "trusted_reputation": settings.TRUSTED_REPUTATION, "trusted_days": settings.TRUSTED_MIN_ACCOUNT_DAYS,
        "low_reputation": settings.LOW_REPUTATION_THRESHOLD,
    })


def privacy(request):
    return render(request, "core/privacy.html", {
        "retention_rules": RULES,
        "controller_name": settings.CONTROLLER_NAME,
        "controller_address": settings.CONTROLLER_ADDRESS,
        "privacy_updated": settings.PRIVACY_UPDATED,
        "session_days": settings.SESSION_COOKIE_AGE // 86400,
        "backup_days": settings.BACKUP_KEEP_DAYS,
        "error_monitoring": bool(settings.SENTRY_DSN),
    })


def error_403(request, exception=None):
    return render(request, "core/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "core/404.html", status=404)
