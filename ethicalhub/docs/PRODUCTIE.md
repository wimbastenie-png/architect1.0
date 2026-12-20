# Productie en beheer

Draaiboek voor het in gebruik nemen en beheren van EthicalHub met Docker Compose op één server.
Voor grotere opstellingen gelden dezelfde onderdelen, alleen elders gehost: beheerde PostgreSQL,
beheerde Redis, meerdere app-containers achter een load balancer.

## Opbouw

```
internet ──443──> Caddy (TLS, HTTP/3, scannerfilter) ──> web (gunicorn/Django, read-only, non-root)
                                                          ├── db (PostgreSQL 16, volume pgdata)
                                                          └── redis (cache voor rate limits, geen persistentie)
```

Alleen Caddy publiceert poorten. `migrate` draait eenmalig vóór `web` start. `backup` is een los
hulpprogramma (profiel `tools`).

## Eerste keer opzetten

1. Een server met Docker en de Compose-plugin. DNS-record (A/AAAA) van je domein naar de server.
   Poorten 80 en 443 open.
2. `cp .env.example .env` en vul in:
   - `DOMAIN`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`
   - sterke, unieke `DJANGO_SECRET_KEY`, `IP_HASH_SALT` en `POSTGRES_PASSWORD`, bv. via
     `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`
   - e-mail (`EMAIL_*`), `DJANGO_ADMINS`, en de privacyvelden (`CONTROLLER_*`, `PRIVACY_CONTACT`)
3. `docker compose up -d --build`. Caddy haalt automatisch een certificaat op.
4. `docker compose exec web python manage.py seed_catalog`, daarna
   `docker compose exec web python manage.py createsuperuser`.
5. Log in, stel 2FA in (verplicht voor beheerders) en controleer `https://<domein>/healthz`.

## Geplande taken (cron op de server)

```cron
# m  h  dom mon dow  command
17   3  *   *   *    cd /srv/ethicalhub && docker compose exec -T web python manage.py check_sources --limit 200
27   3  *   *   *    cd /srv/ethicalhub && docker compose exec -T web python manage.py purge_data
37   3  *   *   *    cd /srv/ethicalhub && docker compose --profile tools run --rm backup
7    */4 *   *   *    cd /srv/ethicalhub && docker compose exec -T web python manage.py notify_moderators
```

Laat cron fouten mailen (`MAILTO=`) of stuur de uitvoer naar je monitoring.

## Monitoring

- **Beschikbaarheid:** laat een externe uptime-monitor `https://<domein>/healthz` controleren. Die
  geeft 200 als database en cache werken, anders 503, zonder details. Docker en Caddy gebruiken
  dezelfde controle intern.
- **Fouten:** serverfouten (HTTP 500) gaan per e-mail naar `DJANGO_ADMINS`. Optioneel kan je
  `SENTRY_DSN` zetten (Sentry of het zelf te hosten GlitchTip). Dan worden geen gebruikersidentiteit,
  IP-adressen, cookies, request-bodies, querystrings of lokale variabelen meegestuurd. Een externe
  dienst is wel een verwerker: vermeld die in de privacyverklaring en sluit een verwerkersovereenkomst.
- **Logs:** `docker compose logs -f web`. De app logt beveiligingsgebeurtenissen (logins, 2FA,
  moderatie, rate limits) met gebruikers-id's en IP-hashes. Toegangslogs met IP-adressen staan
  standaard uit, zowel in gunicorn (`GUNICORN_ACCESS_LOG`) als in Caddy. De Docker-logs roteren op
  grootte (5 × 10 MB per container). Stuur logs alleen naar een externe dienst als die maximaal
  30 dagen bewaart.

## Back-ups en herstel

- `docker compose --profile tools run --rm backup` maakt een `pg_dump` (custom-formaat) in
  `./backups` (`BACKUP_HOST_DIR`), controleert die met `pg_restore --list` en verwijdert back-ups
  ouder dan `BACKUP_KEEP_DAYS` (14). Die termijn staat ook in de privacyverklaring.
- **Kopieer back-ups versleuteld naar een andere locatie**, bv. met restic of borg naar
  objectopslag. Een back-up op dezelfde server beschermt niet tegen verlies van de server.
- **Herstellen:**
  ```bash
  docker compose stop web
  docker compose --profile tools run --rm -e CONFIRM_RESTORE=yes --entrypoint sh backup /restore.sh /backups/<bestand>.dump
  docker compose start web
  ```
- **Oefen het herstel elk kwartaal** op een aparte server of database. Een back-up die nooit
  teruggezet werd, is geen back-up.
- Redis bevat alleen tijdelijke rate-limitgegevens en hoeft niet in de back-up.

## Updates

```bash
git pull
docker compose up -d --build     # bouwt het image opnieuw, draait migraties, herstart web
docker image prune -f
```

Dependabot opent wekelijks PR's voor Python-pakketten en het basisimage. De CI-workflow controleert
elke PR, en elke week ook zonder codewijziging, op bekende kwetsbaarheden (`pip-audit`).

## Bescherming tegen misbruik en bots

- **In de app:** rate limits per account of IP-hash op login, registratie, zoeken, inzenden, melden
  en uitgaande klikken (via Redis, dus over alle workers heen), een honeypotveld bij registratie,
  wachttijd voor nieuwe accounts, strikte CSP en kleine request-bodies.
- **In Caddy:** limiet op de request-grootte, en typische scannerpaden (`/wp-admin`, `/.env`, ...)
  krijgen meteen een 404 zonder de app te belasten.
- **Niet inbegrepen:** volumetrische DDoS-bescherming en een volwaardige WAF. Gebruik daarvoor een
  dienst vóór de server, bv. een CDN met DDoS-bescherming, of CrowdSec met de Caddy-bouncer. Weeg
  dat af tegen de privacyverklaring: zo'n dienst ziet IP-adressen en is dan een verwerker.

## Bij een incident

1. Beperk de schade: zet het account van de betrokken gebruiker op "beperkt", verberg de tool, of
   zet de site tijdelijk uit met `docker compose stop caddy`.
2. Bewaar bewijs vóór je opruimt: logs, een database-back-up en de moderatielog.
3. Roteer geheimen als ze mogelijk gelekt zijn: `DJANGO_SECRET_KEY` (logt iedereen uit),
   databasewachtwoord, API-tokens. Roteer `IP_HASH_SALT` alleen bewust, want oude IP-hashes zijn
   daarna niet meer te koppelen.
4. Gaat het om persoonsgegevens? Beoordeel binnen 72 uur of je de toezichthouder moet verwittigen
   (AVG art. 33) en of je gebruikers moet inlichten (art. 34).
