# EthicalHub: architectuuradvies

## 1. Techstack

| Criterium | Django + PostgreSQL | Next.js + PostgreSQL | SvelteKit + SQLite |
|---|---|---|---|
| Onderhoudbaarheid | Hoog: één taal, stabiele LTS-releases (5.2 LTS tot april 2028), "batteries included" | Middel: snel veranderend ecosysteem (App Router, server actions), veel losse libraries | Middel: klein ecosysteem, minder kant-en-klare auth/admin |
| Beveiliging (standaard) | CSRF, sessies, Argon2, ORM, auto-escaping, clickjacking en security-middleware ingebouwd | Auth, CSRF en rate limiting zelf kiezen en samenstellen | Basis aanwezig, auth en moderatie zelf bouwen |
| Ontwikkelsnelheid | Zeer hoog voor CRUD + moderatie (gratis admin) | Hoog voor UI, lager voor backoffice | Hoog voor UI, laag voor backoffice |
| Hostingkosten | Laag: 1 kleine VM (~€5–10/maand) of PaaS; PostgreSQL + Redis klein | Laag tot middel (serverless kan duur worden bij scraping) | Zeer laag, maar SQLite schaalt beperkt bij gelijktijdige schrijfacties |

**Keuze: Django 5.2 LTS + PostgreSQL (SQLite lokaal) + Redis voor rate limiting.** Het platform is in
de kern formulieren, moderatie en een catalogus: daar is Django sterk in, met de admin als gratis
moderatie-backoffice. De belangrijkste beveiligingsbasis (CSRF, Argon2, escaping, security headers)
staat standaard aan in plaats van dat een klein team die zelf moet samenstellen. Server-side
rendering zonder JavaScript houdt het aanvalsoppervlak klein en maakt een strikte CSP haalbaar.
Eén taal en een LTS-versie beperken het onderhoud.

## 2. Informatiearchitectuur

### Datamodellen

| Model | Belangrijkste velden | Opmerking |
|---|---|---|
| `Category` | name, slug, description, order, `requires_disclosure_context` | Gevoelige categorieën (exploitatie) eisen disclosure-context |
| `License` | name, spdx_id, url, is_open_source | Filter "alleen open source" |
| `Tag` | name, slug | Max. 8 per tool, gevalideerd |
| `Tool` | name, slug, category, tags, license, summary, purpose, legal_notes, install_instructions, practice_environment, disclosure_context, homepage/source/docs_url, platforms, level, is_curated, status (pending/approved/rejected), is_hidden, hidden_reason, flag_reasons, submitted_by, reviewed_by/at | Alleen `approved` + niet verborgen is publiek |
| `LearningPath` | title, slug, role (student/pentester/bugbounty/blueteam/ctf), level, summary, introduction, estimated_hours, is_published | Redactioneel beheerd (admin/seed), geen community-inzendingen |
| `PathStep` | path, order, title, tool (optioneel), explanation, exercise | Link naar een tool alleen zolang die publiek zichtbaar is |
| `StepProgress` | user, step, completed_at | Eigen voortgang per gebruiker |
| `SourceCheck` | tool, checked_at, status, http_status, repo_id, full_name, archived, latest_release, note | Historiek van automatische broncontroles; `Tool` bewaart de goedgekeurde baseline (repo-id, eigenaar/naam) en de laatste status |
| `ReviewVote` | tool, reviewer, recommendation, note | Aanbeveling van een vertrouwde reviewer; moderator beslist |
| `Appeal` | tool, user, decision (snapshot), reason, status, handled_by/at, decision_note | Eén open bezwaar per tool; één per beslissing |
| `Notification` | user, message, url (alleen intern pad), read_at | In-app berichten over beslissingen |
| `DigestLog` | sent_at, signature, recipients | Voorkomt dat een ongewijzigde digest opnieuw wordt gemaild |
| `ToolVersion` | tool, version, released_on, release_notes_url, is_latest | Uniek per tool+versie |
| `Rating` | tool, user, score 1–5, comment | Eén per gebruiker per tool (DB-constraint) |
| `Report` | tool, reporter, reason, details, status, handled_by/at, resolution_note | Eén open melding per gebruiker per tool |
| `OutboundClick` | tool, user, kind, ip_hash, user_agent, created_at | "Downloadlog"; alleen gehasht IP |
| `ModerationAction` | tool, report, actor, action, note | Append-only audit trail |
| `TwoFactorDevice` / `RecoveryCode` | secret, confirmed, last_used_step / code_hash (HMAC), used_at | TOTP-2FA met replaybescherming; herstelcodes eenmalig en gehasht |
| `Profile` / `TermsAcceptance` | terms_version, is_restricted, reputation / version, accepted_at, ip_hash | Bewijs van akkoord per versie |

### Pagina's

| Pad | Functie |
|---|---|
| `/` | Zoekbalk, categorieën, startpunt voor beginners |
| `/tools/` | Bladeren, zoeken, filteren (categorie, niveau, tag, open source), sorteren |
| `/leerpaden/` | Leerpaden per rol en niveau, met eigen voortgang |
| `/leerpaden/<slug>/` | Stappen met uitleg, opdracht (lab/oefenplatform) en link naar de tool |
| `/tools/<slug>/` | Detail: doel, juridisch, installatie, oefenomgeving, versie, beoordelen, melden |
| `/ga-naar/<slug>/<soort>/` | Tussenpagina met waarschuwing, gelogde redirect naar officiële bron |
| `/tools/inzenden/` | Inzendformulier (login + akkoord + accountleeftijd) |
| `/account/…` | Registreren, inloggen, voorwaarden accepteren, eigen inzendingen en meldingen |
| `/moderatie/beoordelen/` | Reviewers: aanbevelingen bij inzendingen |
| `/account/bezwaar/<slug>/`, `/account/berichten/` | Bezwaar indienen, berichten over beslissingen |
| `/moderatie/` | Wachtrij: inzendingen (gesignaleerde eerst), meldingen, verborgen tools, klikpieken, audit trail |
| `/voorwaarden/`, `/beleid/` | Gebruiksvoorwaarden, inhoudsbeleid met geweigerde categorieën |

## 3. Catalogusontwerp

- **Index, geen host.** Het platform slaat alleen metadata op en linkt naar officiële repositories
  en documentatie. Er zijn geen file-uploads (`FILE_UPLOAD_MAX_MEMORY_SIZE = 0`).
- **Verplichte velden per tool:** doel, juridische kanttekeningen, installatie-instructies, veilige
  oefenomgeving. Zo leert een beginner meteen het kader, en vindt een professional snel de juiste bron.
- **Gecureerd vs. community:** de redactie beheert de startcatalogus (`seed_catalog`, 20 tools,
  o.a. Nmap, Wireshark, Burp Suite Community, ZAP, Metasploit, John the Ripper, Hashcat, Ghidra,
  Autopsy, Volatility, Aircrack-ng, OWASP Juice Shop, DVWA). Community-inzendingen krijgen een eigen badge.
- **Eerlijke licentie-info:** Burp Suite Community staat er als "gratis, niet open source".
- **Niveaus** (beginner/gevorderd/expert) en de oefenomgeving per tool maken leerpaden mogelijk.

## 4. Misbruikbeperking zonder verificatie

| Maatregel | Waar in de code |
|---|---|
| Expliciet akkoord (voorwaarden + toestemming systeemeigenaar + 16+) bij registratie, gelogd per versie | `accounts/forms.py`, `accounts/models.py::record_acceptance` |
| Nieuwe voorwaardenversie dwingt opnieuw akkoord af voor inzenden/melden/beoordelen | `accounts/decorators.py::terms_required`, `TERMS_VERSION` |
| Tussenpagina met juridische kanttekening vóór elke externe link (anoniem: één keer per sessie) | `catalog/views.py::outbound` |
| Geen open redirect: alleen URL's uit de database | `outbound` |
| Inzendingen altijd `pending`; vier-ogenprincipe (geen goedkeuring van eigen inzending) | `services.create_submission`, `views.moderate_tool` |
| URL-validatie: alleen https, erkende codehosts, geen IP's, `.onion`, paste-sites, filehosts of directe binaries | `catalog/screening.py`, `core/policy.py` |
| Automatische signalering van risicotermen (ransomware, stealer, crypter, CVE zonder patchcontext, …) → bovenaan de wachtrij, niet automatisch geweigerd | `screening.flag_reasons` |
| Gevoelige categorie vereist disclosure-context | `ToolSubmissionForm.clean` |
| Meldfunctie; community-tool wordt automatisch verborgen bij ≥3 ernstige meldingen van verschillende accounts die minstens 72 u oud en niet beperkt zijn (wegwerpaccounts tellen niet mee, hun meldingen komen wel in de wachtrij); gecureerde tools worden geëscaleerd in plaats van verborgen (tegen brigading) | `services.create_report` |
| Rate limiting per gebruiker of gehasht IP (login, registratie, inzenden, melden, beoordelen, zoeken, uitgaande klikken) | `core/ratelimit.py`, `RATE_LIMITS` |
| Wachttijd van 24 u voor nieuwe accounts om in te zenden; max. 3 geslaagde inzendingen per 24 u (mislukte formulierpogingen tellen niet), max. 5 open inzendingen | `views.submit_tool` |
| Logging van uitgaande klikken met HMAC-gehasht IP; overzicht van uitschieters voor moderatoren | `OutboundClick`, `moderation/queue.html` |
| Accounts beperken zonder ze te verwijderen (audit trail blijft) | `Profile.is_restricted` |
| Dagelijkse broncontrole: verdwenen of vervangen repository (andere id onder dezelfde link, bait-and-switch) verbergt een community-tool tot herbeoordeling; eigendomsoverdracht en problemen bij gecureerde tools komen in de wachtrij; gearchiveerde projecten krijgen een waarschuwing; tijdelijke API-fouten veranderen niets | `catalog/sourcecheck.py`, `check_sources` |
| Reputatie uit moderatie-uitkomsten (herberekend, dus omkeerbaar): lage reputatie → 1 inzending/dag en meldingen tellen niet voor auto-hide; vertrouwd → ruimer quotum, nooit zonder moderatie | `moderation/reputation.py` |
| Vertrouwde reviewers (door moderatoren aangeduid) geven gemotiveerde aanbevelingen; niet op eigen inzending | `moderation/services.cast_vote` |
| Bezwaarprocedure met vier-ogenprincipe (niet de indiener en niet wie de beslissing nam); gegrond = terug naar wachtrij of herstel | `moderation/services.decide_appeal` |
| Berichten aan gebruikers bij beslissingen (met reden); e-maildigest aan moderatoren bij open werk | `moderation/services.notify`, `notify_moderators` |
| TOTP-2FA (optioneel voor iedereen, verplicht voor moderatoren/staff), login in twee stappen met rate limit, max. 5 pogingen en geen hergebruik van codes; admin-login omgeleid | `accounts/twofactor.py`, `accounts/middleware.py` |
| Wachtwoordherstel (1 uur geldig, rate limited, geen automatische login zodat 2FA blijft gelden) en weigering van gelekte wachtwoorden (HIBP k-anonimiteit) | `accounts/security_views.py`, `accounts/validators.py` |
| Bewaartermijnen met dagelijkse opschoning (kliklog 90 d, IP-hash bij akkoord 365 d), zelf gegevens downloaden en account verwijderen (anonimisering) | `core/retention.py`, `purge_data`, `accounts/data.py` |
| Append-only audit trail van alle moderatieacties | `ModerationAction`, admin zonder wijzigrechten |
| Honeypotveld tegen bots bij registratie | `SignupForm.website` |
| Gepubliceerd inhoudsbeleid met geweigerde categorieën | `core/policy.py`, `/beleid/` |

**Beveiligingsbasis:** CSRF-middleware op alle formulieren, Argon2id-wachtwoordhashing met minimaal
12 tekens en Djangos validators, ModelForms met lengte- en formaatvalidatie, auto-escaping (geen
`|safe` op gebruikersinvoer), strikte CSP zonder inline scripts of stijlen, HSTS, `X-Frame-Options: DENY`,
nosniff, Referrer-Policy, Permissions-Policy, COOP/CORP, veilige cookies in productie, admin op
instelbaar pad, `no-store` voor ingelogde pagina's, kleine request-bodies.

### Restrisico's (eerlijk benoemd)

- **Geen verificatie = geen echte verantwoording.** Een akkoordverklaring schrikt af en levert bewijs
  op, maar houdt een kwaadwillende niet tegen. Wegwerpaccounts blijven mogelijk; rate limits en
  wachttijden vertragen ze alleen.
- **Dual use blijft bestaan.** Nmap of Metasploit zijn ook voor aanvallers nuttig. Het platform voegt
  weinig toe aan wat al publiek is, maar kan dat risico niet wegnemen.
- **Moderatie is mensenwerk.** Trefwoordsignalering mist verhulde inzendingen. De broncontrole ziet
  verdwijnen, vervangen en eigendomsoverdracht, maar niet kwaadaardige commits door de echte
  eigenaar of een gecompromitteerd account; daarvoor blijven meldingen en herbeoordeling nodig.
- **Meldingen kunnen misbruikt worden** om community-tools te laten verbergen. Moderatoren moeten
  auto-hides snel herbeoordelen.
- **2FA-geheimen staan onversleuteld in de database** (zoals bij de meeste Django-oplossingen): wie de database leest, kan codes genereren. Beperk databasetoegang en versleutel back-ups.
- **Accountverwijdering anonimiseert, maar wist niet alles:** inzendingen, meldingen en de moderatielog blijven bestaan zonder naam. Vrije tekst die de gebruiker zelf schreef (bv. in een melding) kan nog naar die persoon verwijzen.
- **IP-hashing is pseudonimisering, geen anonimisering** (AVG/GDPR blijft van toepassing). VPN's en
  Tor omzeilen IP-limieten.
- **Eén server is één storingspunt.** De Compose-opstelling is bedoeld voor een kleine start. Zonder offsite back-ups en een geoefend herstel is een defecte server gegevensverlies. Volumetrische DDoS-aanvallen vangt de opstelling niet op.
- **Afhankelijkheden zijn niet exact gepind.** Builds kunnen een nieuwere patchversie binnenhalen dan getest. `pip-audit` en Dependabot beperken het risico, een lockfile met hashes zou het wegnemen.
- **Juridisch:** aansprakelijkheid en de reikwijdte van strafbepalingen rond "hulpmiddelen" voor
  computercriminaliteit verschillen per land; laat dit door een jurist toetsen.

## 7. Roadmap

1. ~~**Zoeken en ontdekken:** PostgreSQL full-text search en leerpaden per niveau en rol.~~ Gedaan: gewogen full-text search (Nederlandse stemming, prefix-matching, websearch-operatoren) en vijf leerpaden met voortgang. Vervolg: GIN-index via een gegenereerde `search_vector`-kolom zodra de catalogus groeit, en `pg_trgm` voor tikfouten.
2. ~~**Integriteit van bronnen.**~~ Gedaan: `check_sources` (GitHub/GitLab) met baseline per repository, herbeoordelingswachtrij en releasesynchronisatie. Vervolg: andere codehosts (Codeberg, SourceForge), controle van homepage/docs-links, en signalering bij lange inactiviteit.
3. ~~**Moderatie volwassener maken.**~~ Gedaan: reputatie met tiers, reviewer-aanbevelingen, bezwaarprocedure, berichten en moderatorendigest. Vervolg: e-mailnotificaties voor gebruikers (opt-in), statistieken per moderator, en een tijdslimiet (SLA) op de wachtrij.
4. ~~**Accountbeveiliging.**~~ Gedaan: TOTP-2FA met herstelcodes (verplicht voor moderatoren en staff), wachtwoordherstel en -wijziging, controle op gelekte wachtwoorden. Vervolg: passkeys/WebAuthn, versleutelde opslag van TOTP-geheimen, en een overzicht van actieve sessies met "overal uitloggen".
5. ~~**Privacy en compliance.**~~ Gedaan: privacyverklaring met bewaartermijnen uit de code, dagelijkse opschoning (`purge_data`), export en verwijdering van het eigen account, verwerkingsregister en checklist voor de juridische review. Vervolg: de juridische review zelf (niet te automatiseren), e-mailbevestiging bij wijziging van e-mailadres, en anonimisering van langdurig inactieve accounts.
6. ~~**Productie en monitoring.**~~ Gedaan: Docker-image (read-only, non-root) met Compose-stack (Caddy met automatische HTTPS, PostgreSQL, Redis), CI-workflow voor EthicalHub (tests op SQLite en PostgreSQL, `check --deploy`, `pip-audit`, Docker-smoketest), Dependabot, health check, foutmeldingen per e-mail en optioneel Sentry met strikte privacy-instellingen, back-up- en herstelscripts, draaiboek in `docs/PRODUCTIE.md`. Vervolg: een gepinde lockfile met hashes, versleutelde offsite back-ups automatiseren, en een CDN/WAF vóór de server bij groei.
