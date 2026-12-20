"""Curated starter learning paths.

Every exercise stays inside the learner's own lab or a platform built for practice.
Steps reference catalogue tools by slug (see catalog/seed_data.py); a missing slug is skipped.
"""

LAB_RULE = (
    "Spelregel voor het hele pad: je werkt uitsluitend in je eigen lab, op bewust kwetsbare "
    "oefenapps of op platformen die daarvoor bedoeld zijn. Nooit op systemen van anderen zonder "
    "schriftelijke toestemming."
)

PATHS = [
    {
        "slug": "eerste-stappen-eigen-lab",
        "title": "Eerste stappen: je eigen lab",
        "role": "student", "level": "beginner", "estimated_hours": 6, "order": 10,
        "summary": "Bouw een veilig oefenlab en leer de basis van verkennen, verkeer lezen en noteren.",
        "introduction": "Voor wie net begint. Je zet een geïsoleerd lab op en leert de eerste tools kennen "
                        "zonder risico voor anderen. Nodig: een computer met 8 GB RAM en virtualisatiesoftware.\n\n" + LAB_RULE,
        "steps": [
            ("Een geïsoleerd lab opzetten", None,
             "Een eigen lab is de enige plek waar je vrij mag experimenteren. Isolatie voorkomt dat je per ongeluk andere netwerken raakt.",
             "Installeer VirtualBox of VMware. Maak een host-only netwerk aan. Zet daarin een Linux-VM (bv. Kali of Ubuntu) "
             "en een bewust kwetsbare VM (bv. Metasploitable 2). Controleer dat de kwetsbare VM geen internettoegang heeft."),
            ("Een kwetsbare webapp draaien", "dvwa",
             "DVWA is gemaakt om op te oefenen en heeft instelbare moeilijkheidsniveaus.",
             "Start DVWA in Docker binnen je lab, log in met de standaardgegevens en zet het niveau op 'low'. "
             "Lees bij elke module eerst de uitleg over de kwetsbaarheid."),
            ("Je lab verkennen met Nmap", "nmap",
             "Verkenning is de eerste fase van elke test: welke hosts en diensten zijn er?",
             "Scan alleen je host-only subnet (bv. 192.168.56.0/24) met een ping-scan en daarna een versiescan op de "
             "kwetsbare VM. Noteer per open poort de dienst en versie."),
            ("Netwerkverkeer lezen met Wireshark", "wireshark",
             "Wie verkeer kan lezen, begrijpt beter wat tools en aanvallen precies doen.",
             "Start een capture op de lab-interface terwijl je inlogt op DVWA. Zoek het HTTP-POST-verzoek en zie waarom "
             "onversleuteld HTTP een risico is. Herhaal met een van de SampleCaptures van wiki.wireshark.org."),
            ("Bevindingen bijhouden", "dradis-ce",
             "Goed noteren is net zo belangrijk als vinden: zonder bewijs en context is een bevinding niets waard.",
             "Leg in Dradis (of een eenvoudig notitiebestand) je lab-scope vast en documenteer twee bevindingen met "
             "beschrijving, bewijs, impact en aanbeveling."),
        ],
    },
    {
        "slug": "webapplicaties-testen",
        "title": "Webapplicaties testen volgens OWASP",
        "role": "pentester", "level": "intermediate", "estimated_hours": 14, "order": 20,
        "summary": "Van methodologie naar onderbouwde bevindingen: proxy, scanner en handmatige validatie.",
        "introduction": "Voor wie de basis kent en webapplicaties gestructureerd wil leren testen. Je volgt de OWASP-"
                        "methodologie en oefent op apps die daarvoor gemaakt zijn.\n\n" + LAB_RULE,
        "steps": [
            ("Methodologie en scope", "owasp-wstg",
             "Een test zonder methode mist dingen en zonder scope is hij mogelijk onrechtmatig.",
             "Lees de inleiding en de hoofdstukken Information Gathering en Authentication van de WSTG. "
             "Schrijf een korte testscope voor je lokale Juice Shop: wat valt binnen, wat erbuiten."),
            ("Oefendoel klaarzetten", "owasp-juice-shop",
             "Juice Shop bevat tientallen realistische kwetsbaarheden en een scorebord om je voortgang te volgen.",
             "Start Juice Shop lokaal in Docker en zoek het scorebord. Kies drie uitdagingen van één of twee sterren."),
            ("Verkeer onderscheppen met een proxy", "burp-suite-community",
             "Een intercepting proxy laat zien wat de browser echt verstuurt en maakt het mogelijk dat aan te passen.",
             "Configureer een aparte testbrowser via Burp. Onderschep een login op Juice Shop, stuur het verzoek naar "
             "Repeater en onderzoek hoe de applicatie reageert op aangepaste parameters."),
            ("Geautomatiseerde baseline-scan", "zap",
             "Scanners vinden laaghangend fruit snel, maar geven ook vals-positieven die je moet beoordelen.",
             "Voer een ZAP-baseline-scan uit op je lokale Juice Shop. Beoordeel drie meldingen: echt probleem of niet, en waarom?"),
            ("Injectie handmatig en met tooling valideren", "sqlmap",
             "Eerst begrijpen, dan automatiseren: zo kun je de impact onderbouwen en blijf je binnen het minimale bewijs.",
             "Los de SQL-injectiemodule van DVWA eerst handmatig op. Valideer daarna met sqlmap tegen dezelfde lokale "
             "pagina en vergelijk wat de tool doet met je handmatige aanpak."),
            ("Rapporteren", "dradis-ce",
             "De klant betaalt voor het rapport: helder, reproduceerbaar en met concrete aanbevelingen.",
             "Schrijf voor twee bevindingen een rapportitem met risico-inschaling (bv. CVSS), reproductiestappen en herstelvoorstel."),
        ],
    },
    {
        "slug": "bug-bounty-verantwoord-beginnen",
        "title": "Bug bounty: verantwoord beginnen",
        "role": "bugbounty", "level": "intermediate", "estimated_hours": 10, "order": 30,
        "summary": "Programmaregels lezen, binnen scope werken en een rapport schrijven dat geaccepteerd wordt.",
        "introduction": "Bug bounty is alleen legaal binnen de regels van het programma. Dit pad legt de nadruk op scope, "
                        "beperkingen en goede rapportage. Oefen eerst op labs voordat je een echt programma benadert.\n\n" + LAB_RULE,
        "steps": [
            ("Programmaregels en safe harbor", None,
             "De regels bepalen wat je mag testen, hoe snel, en welke kwetsbaarheidstypes worden uitgesloten.",
             "Kies een publiek programma op een bekend platform en vat samen: scope, uitgesloten domeinen en testtypes, "
             "limieten voor geautomatiseerd verkeer en de safe-harbor-bepaling. Test nog niets."),
            ("Aanvalsoppervlak binnen scope", "amass",
             "Assets ontdekken is nuttig, maar alles wat buiten scope valt, laat je liggen.",
             "Gebruik Amass in passieve modus op een domein dat je zelf bezit. Leg uit welke resultaten je bij een echt "
             "programma zou moeten uitfilteren omdat ze buiten scope vallen."),
            ("Bekende problemen controleren met mate", "nuclei",
             "Veel programma's beperken scanners. Te veel verkeer kan diensten verstoren en je uitsluiten.",
             "Draai Nuclei tegen een lokale bewust kwetsbare container (bv. uit Vulhub) met een lage rate limit. "
             "Zoek in de documentatie hoe je snelheid en templates beperkt."),
            ("Handmatig verdiepen", "burp-suite-community",
             "De beste bevindingen komen uit begrip van de applicatielogica, niet uit scanners.",
             "Werk drie labs over toegangscontrole af in de gratis PortSwigger Web Security Academy."),
            ("Een rapport dat geaccepteerd wordt", None,
             "Een duidelijk rapport met minimale, reproduceerbare stappen voorkomt discussie en duplicaten.",
             "Schrijf een rapport voor een van je Academy-bevindingen: samenvatting, impact, stappen, bewijs en "
             "herstelvoorstel. Vermeld dat je geen gegevens van anderen hebt ingezien of bewaard."),
        ],
    },
    {
        "slug": "blue-team-detectie-forensics",
        "title": "Blue team: detectie en forensics",
        "role": "blueteam", "level": "intermediate", "estimated_hours": 12, "order": 40,
        "summary": "Verkeer analyseren, kwetsbaarheden beheren en schijf- en geheugenonderzoek doen.",
        "introduction": "Voor SOC-analisten en incidentresponders in opleiding. Je werkt met publieke oefenbestanden en "
                        "je eigen omgeving.\n\n" + LAB_RULE,
        "steps": [
            ("Verdacht verkeer herkennen", "wireshark",
             "Afwijkingen in verkeer zijn vaak het eerste signaal van een incident.",
             "Open een publieke oefen-pcap (bv. van malware-traffic-analysis.net-oefeningen of de Wireshark SampleCaptures). "
             "Identificeer de betrokken hosts, gebruikte protocollen en tijdlijn van gebeurtenissen."),
            ("Eigen infrastructuur scannen", "openvas",
             "Kwetsbaarheidsbeheer voorkomt incidenten: weet wat er draait en wat er gepatcht moet worden.",
             "Scan je lab-VM's met OpenVAS. Prioriteer de vijf belangrijkste bevindingen en beschrijf per bevinding de oplossing."),
            ("Schijfforensics", "autopsy",
             "Forensisch onderzoek vraagt een vaste werkwijze: integriteit bewaken, tijdlijn opbouwen, onderbouwen.",
             "Laad een publieke oefen-image (bv. van NIST CFReDS) in Autopsy. Bereken en noteer de hash van de image, "
             "bouw een tijdlijn en beantwoord de onderzoeksvragen van de dataset."),
            ("Geheugenanalyse", "volatility-3",
             "Het geheugen bevat sporen die nooit op schijf komen, zoals actieve verbindingen en processen.",
             "Analyseer een publieke oefen-geheugendump met Volatility 3: lijst processen en netwerkverbindingen en "
             "markeer wat afwijkt van een normaal systeem."),
            ("Incidentrapport", "dradis-ce",
             "Een goed incidentrapport helpt herstel en voorkomt herhaling.",
             "Schrijf een kort rapport over je geheugen- of schijfonderzoek: tijdlijn, bevindingen, bewijs en aanbevelingen."),
        ],
    },
    {
        "slug": "ctf-starter",
        "title": "CTF-starter",
        "role": "ctf", "level": "beginner", "estimated_hours": 8, "order": 50,
        "summary": "De klassieke CTF-categorieën verkennen: web, forensics, crypto/hashes en reverse engineering.",
        "introduction": "Capture The Flag-wedstrijden zijn de leukste manier om te oefenen. Alle opdrachten gebruiken "
                        "uitdagingen die organisatoren daarvoor beschikbaar stellen (bv. picoCTF, OverTheWire).\n\n" + LAB_RULE,
        "steps": [
            ("Werken op de commandoregel", None,
             "Bijna elke CTF vraagt vlotheid met Linux-commando's.",
             "Werk de eerste tien levels van OverTheWire Bandit af en noteer per level welk commando je leerde."),
            ("Web-uitdagingen", "owasp-juice-shop",
             "Webchallenges draaien om het lezen van broncode, requests en foutmeldingen.",
             "Los vijf één-ster-uitdagingen van je lokale Juice Shop op en leg per uitdaging uit welke fout de app maakt."),
            ("Pakketanalyse", "wireshark",
             "Forensics-challenges verbergen vlaggen vaak in netwerkverkeer.",
             "Los twee forensics-challenges met een pcap-bestand op bij picoCTF (practice-gedeelte)."),
            ("Hashes en wachtwoorden", "john-the-ripper",
             "Leer waarom zwakke wachtwoorden en snelle hashfuncties een risico zijn.",
             "Maak in je lab zelf een paar testaccounts met zwakke wachtwoorden en controleer met John the Ripper hoe snel "
             "die gevonden worden. Leg uit waarom bcrypt of Argon2 beter beschermt dan MD5."),
            ("Reverse engineering", "ghidra",
             "Reversing leert je hoe programma's echt werken, ook zonder broncode.",
             "Open een beginner-crackme van picoCTF in Ghidra, zoek de functie die de invoer controleert en leid de vlag af."),
        ],
    },
]
