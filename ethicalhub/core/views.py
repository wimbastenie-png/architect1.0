from django.shortcuts import render

from catalog.models import Category, Tool
from learning.models import LearningPath

from .policy import REFUSED_CATEGORIES


def home(request):
    categories = Category.objects.all()
    beginner_tools = Tool.objects.visible().filter(level=Tool.Level.BEGINNER).select_related("category")[:6]
    paths = LearningPath.objects.published()[:3]
    return render(request, "core/home.html", {"categories": categories, "beginner_tools": beginner_tools, "paths": paths})


def terms(request):
    return render(request, "core/terms.html")


def policy(request):
    return render(request, "core/policy.html", {"refused": REFUSED_CATEGORIES})


def error_403(request, exception=None):
    return render(request, "core/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "core/404.html", status=404)
