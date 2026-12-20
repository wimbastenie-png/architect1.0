# EthicalHub (MVP)

Gecureerde index van beveiligingstools voor ethische hackers: bladeren, zoeken, filteren,
detailpagina's met doel, juridische kanttekeningen, installatie en oefenomgeving; accounts met
akkoordverklaring; inzenden met moderatie; meldfunctie; beoordelingen.

Architectuur, catalogusontwerp, misbruikbeperking en roadmap: zie [docs/ARCHITECTUUR.md](docs/ARCHITECTUUR.md).

## Lokaal starten (Python 3.11+)

```bash
cd ethicalhub
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DJANGO_DEBUG=1                # Windows PowerShell: $env:DJANGO_DEBUG="1"
python manage.py migrate
python manage.py seed_catalog        # 11 categorieën, 20 tools, 5 leerpaden, groep 'Moderatoren'
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000. Beheer (admin) staat op `/beheer-admin/` (instelbaar via `DJANGO_ADMIN_PATH`).
Moderatiewachtrij: `/moderatie/` voor leden van de groep **Moderatoren** of superusers.
Een moderator toevoegen: admin → Gebruikers → gebruiker → groep "Moderatoren".

In DEBUG-modus is de wachttijd voor nieuwe accounts 0 uur, zodat je meteen kunt testen.

## Zoeken

Met PostgreSQL (`POSTGRES_DB` gezet) gebruikt de catalogus gewogen full-text search: Nederlandse
stemming, prefix-matching (`wire` vindt Wireshark) en operatoren (`"exacte zin"`, `-uitsluiten`, `or`).
Op SQLite (lokaal) valt de zoekfunctie terug op een eenvoudige tekstmatch.

## Tests

```bash
DJANGO_DEBUG=1 python manage.py test
# Ook de PostgreSQL-specifieke zoektests draaien:
DJANGO_DEBUG=1 POSTGRES_DB=ethicalhub POSTGRES_USER=... POSTGRES_PASSWORD=... python manage.py test
```

## Productie (kort)

1. PostgreSQL en Redis (Redis is nodig zodat rate limiting over alle workers heen telt).
2. Zet de variabelen uit `.env.example` (nooit DEBUG aan, een sterke `DJANGO_SECRET_KEY` en `IP_HASH_SALT`).
3. `python manage.py migrate && python manage.py collectstatic --noinput && python manage.py seed_catalog`
4. `gunicorn config.wsgi --workers 3 --bind 127.0.0.1:8000` achter een reverse proxy met TLS (Caddy/nginx).
5. `python manage.py check --deploy` moet schoon zijn (op de HSTS-preload-waarschuwing na).

## Structuur

```
ethicalhub/
├── config/            settings (security, rate limits, policy), urls, wsgi
├── core/              security headers, rate limiter, IP-hashing, inhoudsbeleid, statische pagina's
├── accounts/          registratie met akkoordverklaring, login (rate limited), terms_required
├── catalog/           modellen, zoeken, screening, services (inzending/melding/moderatie), views, seed
├── learning/          leerpaden per rol/niveau, stappen, voortgang, seed
├── templates/         Django-templates (geen inline JS/CSS: strikte CSP)
└── static/css/        stylesheet
```
