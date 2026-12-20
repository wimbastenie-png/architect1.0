from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from catalog.models import Tool
from core.ratelimit import rate_limit

from .models import LearningPath, PathStep, StepProgress


def path_list(request):
    paths = LearningPath.objects.published().annotate(num_steps=Count("steps"))
    role, level = request.GET.get("rol", ""), request.GET.get("niveau", "")
    # Whitelist filter values instead of passing raw input to the ORM.
    if role in LearningPath.Role.values:
        paths = paths.filter(role=role)
    if level in Tool.Level.values:
        paths = paths.filter(level=level)
    done = {}
    if request.user.is_authenticated:
        rows = (StepProgress.objects.filter(user=request.user, step__path__in=paths)
                .values("step__path").annotate(n=Count("id")))
        done = {r["step__path"]: r["n"] for r in rows}
    paths = list(paths)
    for p in paths:
        p.done = done.get(p.pk, 0)
    return render(request, "learning/path_list.html", {
        "paths": paths, "roles": LearningPath.Role.choices, "levels": Tool.Level.choices,
        "role": role, "level": level,
    })


def path_detail(request, slug):
    path = get_object_or_404(LearningPath.objects.published(), slug=slug)
    steps = list(path.steps.select_related("tool", "tool__category"))
    done_ids = set()
    if request.user.is_authenticated:
        done_ids = set(StepProgress.objects.filter(user=request.user, step__path=path).values_list("step_id", flat=True))
    for s in steps:
        s.done = s.pk in done_ids
    return render(request, "learning/path_detail.html", {
        "path": path, "steps": steps, "num_done": len(done_ids),
    })


@login_required
@require_POST
@rate_limit("progress")
def toggle_step(request, slug, step_id):
    step = get_object_or_404(PathStep, pk=step_id, path__slug=slug, path__is_published=True)
    deleted, _ = StepProgress.objects.filter(user=request.user, step=step).delete()
    if not deleted:
        StepProgress.objects.get_or_create(user=request.user, step=step)
    return redirect(f"{step.path.get_absolute_url()}#stap-{step.order}")
