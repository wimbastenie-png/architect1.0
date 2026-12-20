# Checklist juridische review

> Dit is geen juridisch advies. Het is een lijst met vragen die een jurist (bij voorkeur met ervaring
> in IT-strafrecht en gegevensbescherming) vóór livegang moet beantwoorden. Leg antwoorden en
> beslissingen vast in dit document of in een apart memo.

## 1. Strafrecht en dual-use

- Mag een index die naar beveiligingstools linkt worden aangeboden in de landen waar we ons richten?
  Relevante kaders zijn o.a.:
  - EU-richtlijn 2013/40/EU (aanvallen op informatiesystemen), art. 7 over hulpmiddelen;
  - in Nederland art. 139d Sr;
  - in België de bepalingen over hacking en hulpmiddelen daarvoor in het Strafwetboek. Let op de
    nummering in het nieuwe Strafwetboek.
- Volstaan de geweigerde categorieën in het inhoudsbeleid (`core/policy.py`) en de eis van disclosure-context bij exploits?
- Hoe zwaar wegen de akkoordverklaring ("alleen op systemen waarvoor ik toestemming heb") en de
  interstitial vóór externe links als bewijs van goede trouw?
- Welke procedure volgen we bij een vordering of verzoek van politie of justitie (wie beslist, welke
  gegevens, bewaring)?

## 2. Digital Services Act (Verordening (EU) 2022/2065)

- Is het platform een hostingdienst en/of online platform? Gebruikers zenden inhoud in die publiek wordt
  getoond, dus waarschijnlijk wel.
- Melding en actie (art. 16): voldoet de meldfunctie, ook voor niet-ingelogde melders?
- Motivering (art. 17): gebruikers krijgen een bericht met reden bij weigeren of verbergen. Is de
  inhoud volledig (rechtsgrond of voorwaarde, automatisch of niet, mogelijkheid tot bezwaar)?
- Contactpunten voor autoriteiten en gebruikers (art. 11–12) en wettelijke vertegenwoordiger als we
  niet in de EU gevestigd zijn (art. 13).
- Gelden de uitzonderingen voor micro- en kleine ondernemingen? Welke verplichtingen blijven dan over
  (o.a. interne klachtafhandeling en transparantierapportage)?

## 3. Gegevensbescherming (AVG)

- Privacyverklaring (`/privacy/`) en verwerkingsregister (`docs/VERWERKINGSREGISTER.md`) aanvullen
  en goedkeuren.
- Belangenafweging voor de verwerkingen op basis van gerechtvaardigd belang: kliklog, IP-hashes, reputatie, moderatie.
- Zijn de bewaartermijnen proportioneel (90 d kliklog, 365 d IP-hash bij akkoord)?
- Is anonimisering in plaats van volledige wissing bij accountverwijdering verdedigbaar op grond van art. 17.3.e?
- Minimumleeftijd 16 jaar: bevestigen per doelland (art. 8 AVG, nationale leeftijdsgrenzen).
- Verwerkersovereenkomsten en eventuele doorgifte buiten de EER.
- Procedure bij datalekken (art. 33–34): wie meldt, binnen 72 uur.

## 4. Voorwaarden en aansprakelijkheid

- Gebruiksvoorwaarden (`templates/core/terms.html`) toetsen aan het consumentenrecht. Is de
  aansprakelijkheidsbeperking geldig tegenover consumenten?
- Toepasselijk recht en bevoegde rechter.
- Auteursrecht en merkrecht: namen, beschrijvingen en logo's van tools. We tonen geen logo's en
  linken naar de officiële bron.
- Licentievermelding: klopt het dat we alleen linken en niets herverspreiden?

## 5. Na de review

- [ ] Juridisch nagekeken teksten verwerkt in voorwaarden, beleid en privacyverklaring
- [ ] `TERMS_VERSION` verhoogd als de voorwaarden inhoudelijk wijzigen, want gebruikers moeten opnieuw akkoord gaan
- [ ] `PRIVACY_UPDATED`, `CONTROLLER_NAME`, `CONTROLLER_ADDRESS`, `PRIVACY_CONTACT` ingesteld
- [ ] "Concept"-markering verwijderd uit `templates/core/privacy.html`
