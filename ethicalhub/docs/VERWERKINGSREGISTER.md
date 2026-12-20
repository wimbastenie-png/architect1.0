# Verwerkingsregister (AVG art. 30) – concept

> **Concept.** Vul de gemarkeerde velden in en laat het register door een jurist of functionaris
> voor gegevensbescherming nakijken vóór livegang. Houd het bij als de functionaliteit wijzigt.
> De bewaartermijnen komen uit `RETENTION_DAYS` in `config/settings.py` en worden afgedwongen door
> `python manage.py purge_data` (`core/retention.py`).

## Algemeen

| Veld | Waarde |
|---|---|
| Verwerkingsverantwoordelijke | *[naam, adres, ondernemingsnummer]* (`CONTROLLER_NAME`, `CONTROLLER_ADDRESS`) |
| Contact privacy | *[adres]* (`PRIVACY_CONTACT`) |
| Functionaris voor gegevensbescherming | *[naam of "niet aangesteld" met motivering]* |
| Verwerkers | Hosting: *[partij, land]*; database/back-ups: *[partij, land]*; e-mail (SMTP): *[partij, land]* |
| Doorgifte buiten de EER | *[geen / welke partij en welke waarborg (adequaatheidsbesluit, SCC's)]* |
| Beveiliging (art. 32) | HTTPS + HSTS, Argon2id, HMAC-gepseudonimiseerde IP-adressen, 2FA verplicht voor moderatoren, toegang tot de admin alleen voor staff, append-only moderatielog, strikte CSP. Te bevestigen voor de hosting: versleutelde back-ups, beperkte databasetoegang. |

## Verwerkingen

| # | Verwerking | Betrokkenen | Gegevens | Doel | Rechtsgrond | Bewaartermijn | Ontvangers |
|---|---|---|---|---|---|---|---|
| 1 | Accountbeheer | Geregistreerde gebruikers | Gebruikersnaam, wachtwoordhash, optioneel e-mail, registratie- en laatste inlogdatum | Account aanbieden | 6.1.b | Tot het account verwijderd wordt (dan geanonimiseerd) | Hosting |
| 2 | Accountbeveiliging | Gebruikers met 2FA; moderatoren | TOTP-geheim, herstelcode-hashes, laatst gebruikte tijdstap | Ongeautoriseerde toegang voorkomen | 6.1.b; moderatoren 6.1.f | Tot uitschakelen/verwijderen; gebruikte codes 30 d; onafgeronde instelling 1 d | Hosting |
| 3 | Wachtwoordherstel | Gebruikers met e-mail | E-mailadres, eenmalige token (niet opgeslagen) | Toegang herstellen | 6.1.b | Link 1 uur geldig | E-mailprovider |
| 4 | Controle op gelekte wachtwoorden | Iedereen die een wachtwoord kiest | Eerste 5 tekens van de SHA-1-hash van het wachtwoord | Zwakke wachtwoorden weren | 6.1.f | Niet bewaard | Have I Been Pwned (Cloudflare) |
| 5 | Akkoord met voorwaarden | Geregistreerde gebruikers | Versie, tijdstip, IP-hash, verklaring over toestemming | Bewijs van akkoord | 6.1.f | Akkoord: zolang het account bestaat; IP-hash 365 d | Hosting |
| 6 | Catalogus en community | Inzenders, beoordelaars | Inzendingen, beoordelingen met commentaar | Catalogus aanbieden | 6.1.b | Zolang het account bestaat; beoordelingen gewist bij verwijdering | Publiek (inzending zonder naam, beoordeling) |
| 7 | Moderatie en misbruikbestrijding | Inzenders, melders, reviewers, moderatoren | Meldingen, bezwaren, reviewer-aanbevelingen, reputatie, moderatielog, beperkingen | Misbruik voorkomen, verantwoording | 6.1.f | Zolang de tool bestaat; bij accountverwijdering ontkoppeld van identiteit (art. 17.3.e) | Moderatoren; autoriteiten indien wettelijk verplicht (6.1.c) |
| 8 | Kliklog naar externe bronnen | Bezoekers | Tool, tijdstip, IP-hash, user-agent, account | Geautomatiseerd verkeer en misbruik opsporen | 6.1.f | 90 d | Moderatoren (geaggregeerd) |
| 9 | Snelheidslimieten | Bezoekers | IP-hash of account-id in cache | Misbruik en brute force beperken | 6.1.f | Minuten tot 24 uur (cache-TTL) | – |
| 10 | Berichten op het platform | Gebruikers | Berichttekst, gelezen-status | Gebruikers informeren over beslissingen | 6.1.b | Gelezen 180 d, ongelezen 365 d | – |
| 11 | Leervoortgang | Gebruikers | Afgeronde stappen | Functie voor de gebruiker | 6.1.b | Tot verwijdering door de gebruiker | – |
| 12 | Moderatorendigest | Moderatoren | E-mailadres, aantallen open werk | Moderatoren informeren | 6.1.f | Log 90 d | E-mailprovider |
| 13 | Sessies en cookies | Bezoekers | `sessionid`, `csrftoken` | Inloggen, CSRF-bescherming | Strikt noodzakelijk (6.1.b/f) | Max. 14 d | – |
| 14 | Applicatie- en serverlogs | Bezoekers | Applicatielogs: gebruikers-id's, tijdstippen, gebeurtenissen, IP alleen als hash. Toegangslog van webserver/proxy: IP-adres en URL | Beveiliging, foutopsporing | 6.1.f | *[max. 30 d, in te stellen bij de hosting]* | Hosting |
| 15 | Database-back-ups | Alle betrokkenen | Volledige kopie van de database | Herstel na storing of incident | 6.1.f | `BACKUP_KEEP_DAYS` (14 d) | Opslag back-ups *[partij, land]* |
| 16 | Foutmonitoring (optioneel, `SENTRY_DSN`) | Bezoekers bij een fout | URL zonder querystring, browserversie, technische foutgegevens; geen identiteit, IP, cookies of formulierinhoud | Fouten opsporen en verhelpen | 6.1.f | *[termijn van de dienst, max. 90 d]* | *[Sentry/GlitchTip, land]* |

## Rechten van betrokkenen (art. 15–22)

| Recht | Invulling |
|---|---|
| Inzage / overdraagbaarheid | Zelfbediening: JSON-export op `/account/gegevens/` |
| Rectificatie | E-mail zelf aanpassen; overige via `PRIVACY_CONTACT` |
| Wissing | Zelfbediening: accountverwijdering (anonimisering, bewijs bij misbruik blijft ontkoppeld bewaard) |
| Beperking / bezwaar | Via `PRIVACY_CONTACT`, antwoord binnen één maand |
| Geautomatiseerde besluitvorming | Niet van toepassing: automatische signalen leiden hooguit tot tijdelijk verbergen, een moderator beslist |

## Nog te beoordelen

- Is een DPIA (art. 35) nodig? Waarschijnlijk niet (geen grootschalige gevoelige gegevens of profilering), maar documenteer de afweging. Let daarbij op de reputatiescore.
- Verwerkersovereenkomsten met hosting en e-mailprovider afsluiten.
- Belangenafweging (LIA) voor verwerkingen 5, 7, 8 en 9 uitschrijven.
