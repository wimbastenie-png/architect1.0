# Production image for EthicalHub: gunicorn behind a TLS-terminating reverse proxy (see compose.yaml).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Collect static files at build time; the throwaway key is only used for this step.
RUN DJANGO_SECRET_KEY=build-only-not-secret python manage.py collectstatic --noinput -v0 \
    && useradd --system --uid 10001 --home /app --shell /usr/sbin/nologin app \
    && chown -R app:app /app/staticfiles

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "manage.py", "healthcheck"]

CMD ["gunicorn", "config.wsgi", "-c", "gunicorn.conf.py"]
