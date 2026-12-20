"""Source integrity checks for catalogue tools.

Detects when a tool's official repository disappears, is archived, is transferred to another
owner, or is deleted and re-created under the same name (a classic bait-and-switch), and keeps
the latest release in sync.

Security notes:
- Requests only go to fixed API hosts (api.github.com, gitlab.com). Owner/repository names are
  parsed from the stored source_url and validated, so this cannot be abused for SSRF.
- Responses are size-limited and parsed as JSON only; nothing from them is rendered unescaped.
"""

import json
import logging
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import quote, urlsplit

from django.db import transaction
from django.utils import timezone

from .models import ModerationAction, SourceCheck, Tool, ToolVersion

logger = logging.getLogger("security")

USER_AGENT = "EthicalHub-source-check/1.0"
MAX_BYTES = 1_000_000
TIMEOUT = 10
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")

S = Tool.SourceStatus


@dataclass
class RepoInfo:
    """Normalised answer from a code host. `error` set means: don't draw conclusions."""

    host: str = ""
    found: bool = False
    http_status: int | None = None
    repo_id: str = ""
    full_name: str = ""
    archived: bool = False
    pushed_at: datetime | None = None
    release_tag: str = ""
    release_date: date | None = None
    release_url: str = ""
    error: str = ""
    unsupported: bool = False


# --- Fetching -------------------------------------------------------------------------------

def _get_json(url: str, token_env: str, auth_header: str):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    token = os.environ.get(token_env)
    if token:
        headers[auth_header] = f"Bearer {token}" if auth_header == "Authorization" else token
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status, json.loads(resp.read(MAX_BYTES + 1)[:MAX_BYTES] or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise ConnectionError(str(exc)[:200]) from exc


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _github(owner: str, repo: str) -> RepoInfo:
    info = RepoInfo(host="github")
    status, data = _get_json(f"https://api.github.com/repos/{owner}/{repo}", "GITHUB_TOKEN", "Authorization")
    info.http_status = status
    if status in (404, 410, 451):
        return info
    if status != 200 or not isinstance(data, dict):
        info.error = f"GitHub antwoordde {status}" + (" (rate limit?)" if status in (403, 429) else "")
        return info
    info.found = True
    info.repo_id = str(data.get("id", ""))
    info.full_name = str(data.get("full_name", ""))[:200]
    info.archived = bool(data.get("archived") or data.get("disabled"))
    info.pushed_at = _parse_dt(data.get("pushed_at"))
    rstatus, rel = _get_json(f"https://api.github.com/repos/{owner}/{repo}/releases/latest", "GITHUB_TOKEN", "Authorization")
    if rstatus == 200 and isinstance(rel, dict):
        info.release_tag = str(rel.get("tag_name", ""))[:80]
        published = _parse_dt(rel.get("published_at"))
        info.release_date = published.date() if published else None
        info.release_url = str(rel.get("html_url", ""))[:300]
    return info


def _gitlab(path: str) -> RepoInfo:
    info = RepoInfo(host="gitlab")
    base = f"https://gitlab.com/api/v4/projects/{quote(path, safe='')}"
    status, data = _get_json(base, "GITLAB_TOKEN", "PRIVATE-TOKEN")
    info.http_status = status
    if status in (404, 410, 451):
        return info
    if status != 200 or not isinstance(data, dict):
        info.error = f"GitLab antwoordde {status}"
        return info
    info.found = True
    info.repo_id = str(data.get("id", ""))
    info.full_name = str(data.get("path_with_namespace", ""))[:200]
    info.archived = bool(data.get("archived"))
    info.pushed_at = _parse_dt(data.get("last_activity_at"))
    rstatus, rels = _get_json(f"{base}/releases?per_page=1", "GITLAB_TOKEN", "PRIVATE-TOKEN")
    if rstatus == 200 and isinstance(rels, list) and rels and isinstance(rels[0], dict):
        rel = rels[0]
        info.release_tag = str(rel.get("tag_name", ""))[:80]
        released = _parse_dt(rel.get("released_at"))
        info.release_date = released.date() if released else None
        links = rel.get("_links") if isinstance(rel.get("_links"), dict) else {}
        info.release_url = str(links.get("self", ""))[:300]
    return info


def parse_source_url(url: str):
    """Return ('github', owner, repo) / ('gitlab', path) / None for unsupported hosts."""
    parts = urlsplit(url or "")
    host = (parts.hostname or "").lower()
    segments = [s for s in parts.path.split("/") if s]
    if host in ("github.com", "www.github.com") and len(segments) >= 2:
        owner, repo = segments[0], segments[1].removesuffix(".git")
        if NAME_RE.match(owner) and NAME_RE.match(repo):
            return ("github", owner, repo)
    if host in ("gitlab.com", "www.gitlab.com") and len(segments) >= 2:
        if "-" in segments:  # /group/project/-/tree/main
            segments = segments[: segments.index("-")]
        segments[-1] = segments[-1].removesuffix(".git")
        if 2 <= len(segments) <= 10 and all(NAME_RE.match(s) for s in segments):
            return ("gitlab", "/".join(segments))
    return None


def fetch_repo_info(source_url: str) -> RepoInfo:
    target = parse_source_url(source_url)
    if target is None:
        return RepoInfo(unsupported=True)
    try:
        return _github(target[1], target[2]) if target[0] == "github" else _gitlab(target[1])
    except ConnectionError as exc:
        return RepoInfo(host=target[0], error=f"Netwerkfout: {exc}")


# --- Applying a result ----------------------------------------------------------------------

def _owner(full_name: str) -> str:
    return full_name.split("/", 1)[0].lower() if full_name else ""


def classify(tool: Tool, info: RepoInfo) -> tuple[str, str]:
    """Pure decision: (status, note) for this tool given the host's answer."""
    if info.unsupported:
        return S.UNSUPPORTED, "Geen automatische controle voor deze codehost."
    if info.error:
        return S.ERROR, info.error
    if not info.found:
        return S.MISSING, f"Repository niet gevonden (HTTP {info.http_status})."
    if tool.source_repo_id and info.repo_id and info.repo_id != tool.source_repo_id:
        return S.REPLACED, (f"Andere repository onder dezelfde link: id {tool.source_repo_id} → {info.repo_id} "
                            f"({info.full_name}). Mogelijk verwijderd en opnieuw aangemaakt.")
    if tool.source_full_name and _owner(info.full_name) != _owner(tool.source_full_name):
        return S.TRANSFERRED, f"Eigenaar gewijzigd: {tool.source_full_name} → {info.full_name}."
    if info.archived:
        return S.ARCHIVED, "Door de makers gearchiveerd: geen updates of beveiligingsfixes meer."
    if tool.source_full_name and info.full_name.lower() != tool.source_full_name.lower():
        return S.RENAMED, f"Hernoemd: {tool.source_full_name} → {info.full_name}."
    return S.OK, ""


# Statuses that mean the link may no longer point at what moderators approved.
REVIEW_STATUSES = {S.MISSING, S.REPLACED, S.TRANSFERRED}
# Of those, the ones that hide a community tool until a moderator looks at it.
HIDE_STATUSES = {S.MISSING, S.REPLACED}
HIDDEN_REASON = "Tijdelijk verborgen: de bronrepository is gewijzigd of verdwenen."


def _sync_release(tool: Tool, info: RepoInfo) -> None:
    tag = info.release_tag.strip()
    if not tag or len(tag) > 40:
        return
    version, created = ToolVersion.objects.get_or_create(
        tool=tool, version=tag,
        defaults={"released_on": info.release_date, "release_notes_url": info.release_url if info.release_url.startswith("https://") else ""},
    )
    if created or not version.is_latest:
        tool.versions.exclude(pk=version.pk).update(is_latest=False)
        ToolVersion.objects.filter(pk=version.pk).update(is_latest=True)


@transaction.atomic
def apply_check(tool: Tool, info: RepoInfo) -> str:
    status, note = classify(tool, info)
    SourceCheck.objects.create(
        tool=tool, status=status, http_status=info.http_status, repo_id=info.repo_id,
        full_name=info.full_name, archived=info.archived, latest_release=info.release_tag, note=note[:300],
    )
    previous = tool.source_status
    tool.source_checked_at = timezone.now()
    if status == S.ERROR:
        # Transient: keep the previous verdict, only record when we tried.
        tool.save(update_fields=["source_checked_at"])
        return status

    tool.source_status, tool.source_note = status, note[:300]
    if info.found:
        tool.source_pushed_at = info.pushed_at
        if not tool.source_repo_id:  # First successful check sets the baseline.
            tool.source_repo_id, tool.source_full_name = info.repo_id, info.full_name
        if status not in REVIEW_STATUSES:
            _sync_release(tool, info)

    if status in REVIEW_STATUSES and status != previous:
        tool.source_review_needed = True
        if status in HIDE_STATUSES and not tool.is_curated and not tool.is_hidden:
            # Community tools are hidden until a moderator confirms the link.
            tool.is_hidden = True
            tool.hidden_reason = HIDDEN_REASON
        ModerationAction.objects.create(tool=tool, action=ModerationAction.Action.SOURCE_FLAG, note=note[:500])
        if tool.is_hidden and tool.hidden_reason == HIDDEN_REASON and tool.submitted_by_id:
            from moderation.services import notify

            notify(tool.submitted_by, f"Je tool {tool.name} is tijdelijk verborgen: {note[:150]}", tool.get_absolute_url())
        logger.warning("source_flag tool=%s status=%s", tool.pk, status)
    tool.save()
    return status


@transaction.atomic
def accept_current_source(tool: Tool, moderator, note: str = "") -> None:
    """Moderator verified the repository: adopt what the last check saw as the new baseline."""
    last = tool.source_checks.exclude(status__in=[S.ERROR, S.UNSUPPORTED]).first()
    tool.source_review_needed = False
    if last and last.repo_id:  # The repository exists: adopt it as the new baseline.
        tool.source_repo_id, tool.source_full_name = last.repo_id, last.full_name
        tool.source_status, tool.source_note = (S.ARCHIVED if last.archived else S.OK), ""
        if tool.is_hidden and tool.hidden_reason == HIDDEN_REASON:
            tool.is_hidden, tool.hidden_reason = False, ""
    # A missing repository stays 'missing' (and hidden): fix the URL or reject the tool instead.
    tool.save()
    ModerationAction.objects.create(tool=tool, actor=moderator, action=ModerationAction.Action.SOURCE_OK, note=note[:500])
