#!/bin/sh
# Start the stack without Caddy (no real domain needed) and check that the app really serves.
# Used by CI; also handy locally. Requires a filled-in .env (CI generates a throwaway one).
set -eu
cd "$(dirname "$0")/.."

# Pass --no-build to test an image that was already built as ethicalhub:latest.
BUILD_FLAG="--build"
[ "${1:-}" = "--no-build" ] && BUILD_FLAG="--no-build"
docker compose up -d $BUILD_FLAG --wait web
docker compose exec -T web python manage.py healthcheck
docker compose exec -T web python manage.py check --deploy --fail-level WARNING
docker compose exec -T web python manage.py seed_catalog -v0

# HTTP through gunicorn, as the reverse proxy would call it.
docker compose exec -T web python - <<'PY'
import os, urllib.request
host = os.environ["DJANGO_ALLOWED_HOSTS"].split(",")[0]

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

opener = urllib.request.build_opener(NoRedirect)

def get(path, proto=None):
    req = urllib.request.Request("http://127.0.0.1:8000" + path, headers={"Host": host})
    if proto:
        req.add_header("X-Forwarded-Proto", proto)
    try:
        resp = opener.open(req, timeout=10)
    except urllib.error.HTTPError as exc:
        resp = exc
    return resp.status, resp.headers, resp.read().decode(errors="replace")

status, _, body = get("/healthz")
assert status == 200 and '"status": "ok"' in body, (status, body)
status, headers, _ = get("/")
assert status == 301 and headers["Location"].startswith("https://"), (status, dict(headers))
status, headers, body = get("/", proto="https")
assert status == 200 and "Content-Security-Policy" in headers and "Strict-Transport-Security" in headers, status
status, _, body = get("/tools/?q=nmap", proto="https")
assert status == 200 and "Nmap" in body, status
status, _, _ = get("/static/css/site.css", proto="https")
assert status == 200, status
print("smoke test ok")
PY
