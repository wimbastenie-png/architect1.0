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
python manage.py seed_catalog        # 11 categorieën, 20 tools, 5 leerpaden, groepen 'Moderatoren' en 'Reviewers'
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

## Broncontrole (dagelijks inplannen)

`check_sources` controleert per tool of de officiële repository nog bestaat, gearchiveerd is, van
eigenaar wisselde of vervangen werd (andere repository-id onder dezelfde link), en zet de laatste
release als versie. Ondersteund: GitHub en GitLab.

```bash
python manage.py check_sources --dry-run          # tonen, niets wijzigen
python manage.py check_sources --limit 200        # echte run, minst recent gecontroleerd eerst
```

Plan het dagelijks in, bv. met cron: `17 3 * * * cd /srv/ethicalhub && .venv/bin/python manage.py check_sources --limit 200`.
Zet `GITHUB_TOKEN` (alleen leesrechten op publieke repositories) voor een hogere GitHub-limiet.
Verdwenen of vervangen bronnen verbergen community-tools tot een moderator ze beoordeelt;
gecureerde tools en eigendomsoverdrachten komen alleen in de wachtrij ("Broncontrole").

## Moderatie door de community

- **Reputatie** volgt uit moderatiebeslissingen (goedgekeurde/geweigerde inzendingen, terechte/afgewezen meldingen, reviewer-aanbevelingen). Vertrouwde leden krijgen een ruimer inzendquotum; meldingen van leden met lage reputatie tellen niet mee voor automatisch verbergen. Uitleg op `/beleid/#reputatie`.
- **Reviewers**: voeg vertrouwde leden in de admin toe aan de groep **Reviewers**. Zij geven aanbevelingen op `/moderatie/beoordelen/`; moderatoren beslissen.
- **Bezwaar**: indieners kunnen één keer per beslissing bezwaar maken tegen weigeren of verbergen; een andere moderator behandelt het.
- **Berichten**: gebruikers krijgen in-app berichten over beslissingen (`/account/berichten/`).
- **Digest voor moderatoren** (e-mail, alleen als er iets veranderde), bv. elke 4 uur via cron:
  `python manage.py notify_moderators` (`--dry-run` om te bekijken). Stel `EMAIL_HOST` e.a. in (zie `.env.example`).

## Accountbeveiliging

- **Tweestapsverificatie (TOTP)** via `/account/beveiliging/`: QR-code voor elke authenticator-app, 10 herstelcodes (eenmalig, gehasht opgeslagen). Inloggen gebeurt dan in twee stappen; codes kunnen niet hergebruikt worden.
- **Verplicht voor moderatoren, staff en superusers** (`REQUIRE_2FA_FOR_MODERATORS`, standaard aan in productie, uit in DEBUG). Zonder 2FA worden zij naar de instelpagina gestuurd; de admin-login loopt via de gewone login, zodat 2FA niet te omzeilen is.
- **Wachtwoordherstel** via e-mail (link één uur geldig, rate limited; werkt alleen als de gebruiker een e-mailadres opgaf) en **wachtwoord wijzigen**.
- **Gelekte wachtwoorden** worden geweigerd via de Have I Been Pwned-API met k-anonimiteit (alleen 5 tekens van de SHA-1-hash verlaten de server; bij een storing wordt de check overgeslagen). `PWNED_PASSWORDS_CHECK`, standaard aan in productie; vereist uitgaande toegang tot `api.pwnedpasswords.com`.

Na het bijwerken: `python manage.py migrate`. Bestaande moderatoren moeten bij hun volgende bezoek 2FA instellen.

## Privacy en bewaartermijnen

- **Privacyverklaring** op `/privacy/`. De bewaartermijnen in de tabel komen rechtstreeks uit de code (`core/retention.py`), zodat tekst en praktijk niet uit elkaar kunnen lopen. Vul `CONTROLLER_NAME`, `CONTROLLER_ADDRESS` en `PRIVACY_CONTACT` in.
- **Automatische opschoning** met `purge_data`: kliklog na 90 dagen weg, IP-hash bij akkoordverklaringen na 365 dagen gewist, oude berichten, gebruikte herstelcodes, onafgeronde 2FA-instellingen en verlopen sessies weg. Termijnen instelbaar via `RETENTION_*_DAYS`.

  ```bash
  python manage.py purge_data --dry-run   # tellen, niets wijzigen
  ```

  Plan het dagelijks in: `27 3 * * * cd /srv/ethicalhub && .venv/bin/python manage.py purge_data`.
- **Mijn gegevens** (`/account/gegevens/`): download alle eigen gegevens als JSON, wijzig of verwijder je e-mailadres, en verwijder je account. Verwijderen anonimiseert het account: persoonlijke gegevens gaan weg, inzendingen, meldingen en de moderatielog blijven zonder naam bewaard als bewijs bij misbruik. Superusers kunnen zichzelf niet verwijderen.
- **Documentatie:** `docs/VERWERKINGSREGISTER.md` (AVG art. 30, concept) en `docs/JURIDISCHE-REVIEW.md` (vragen voor de jurist).
- Bewaar ook de **serverlogs** (gunicorn, reverse proxy) niet langer dan 30 dagen; dat stel je in bij de hosting.

## Tests

```bash
DJANGO_DEBUG=1 python manage.py test
# Ook de PostgreSQL-specifieke zoektests draaien:
DJANGO_DEBUG=1 POSTGRES_DB=ethicalhub POSTGRES_USER=... POSTGRES_PASSWORD=... python manage.py test
```

## Productie (Docker)

```bash
cp .env.example .env        # invullen: DOMAIN, geheimen, e-mail, privacyvelden
docker compose up -d --build
docker compose exec web python manage.py seed_catalog
docker compose exec web python manage.py createsuperuser
```

De stack bestaat uit Caddy (automatische HTTPS), gunicorn/Django (read-only container, geen root),
PostgreSQL en Redis. Alleen Caddy is van buitenaf bereikbaar. Health check: `/healthz`. Back-up:
`docker compose --profile tools run --rm backup`. Geplande taken, monitoring, back-up/herstel,
updates en incidentaanpak staan in [docs/PRODUCTIE.md](docs/PRODUCTIE.md).

**CI** (`.github/workflows/ethicalhub.yml`, bij elke PR die `ethicalhub/` raakt en wekelijks): tests op
SQLite en PostgreSQL, ontbrekende migraties, `check --deploy`, `pip-audit` op bekende kwetsbaarheden,
en een Docker-smoketest van de volledige stack (`deploy/smoke_test.sh`). Dependabot stelt wekelijks
updates voor.

## Structuur

```
ethicalhub/
├── config/            settings (security, rate limits, policy, logging/monitoring), urls, wsgi
├── core/              security headers, rate limiter, IP-hashing, inhoudsbeleid, bewaartermijnen, statische pagina's
├── accounts/          registratie met akkoordverklaring, login, 2FA, wachtwoordherstel, export en verwijdering
├── catalog/           modellen, zoeken, screening, services (inzending/melding/moderatie), views, seed
├── learning/          leerpaden per rol/niveau, stappen, voortgang, seed
├── moderation/        reputatie, reviewer-aanbevelingen, bezwaren, berichten, moderatorendigest
├── deploy/            Caddyfile, back-up/herstel, Docker-smoketest
├── templates/         Django-templates (geen inline JS/CSS: strikte CSP)
└── static/css/        stylesheet
```
