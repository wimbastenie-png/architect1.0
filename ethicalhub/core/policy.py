"""Content policy as data, so templates, forms and screening share one source of truth."""

REFUSED_CATEGORIES = [
    ("Malware en ransomware", "Kant-en-klare schadelijke software, encryptors, wipers of builders daarvoor."),
    ("Stealers en spyware", "Software die wachtwoorden, cookies, wallets of persoonsgegevens heimelijk wegsluist; stalkerware."),
    ("Remote access trojans en botnets", "RAT's, botnet-panels en C2 die verborgen werken zonder pentest-/red-team-context."),
    ("Ontwijking van detectie", "Crypters, 'FUD'-packers en AV/EDR-ontwijking bedoeld om echte verdediging te omzeilen."),
    ("Exploits zonder disclosure", "Werkende exploits voor niet-gepatchte kwetsbaarheden zonder responsible-disclosure-traject."),
    ("DoS- en stresstools", "Booters/stressers en DDoS-as-a-service."),
    ("Gestolen data", "Gelekte databanken, combolists, credentials, persoonsgegevens of toegang tot gehackte systemen."),
    ("Phishingkits", "Kant-en-klare kits die echte organisaties nabootsen om inloggegevens te stelen."),
    ("Carding en fraude", "Tools voor betaalfraude, accountovername of het omzeilen van KYC."),
]

# Words that send a submission to the top of the moderation queue. They do NOT reject
# automatically: "ransomware detection" or "stealer analysis" can be legitimate.
FLAG_TERMS = [
    "ransomware", "stealer", "infostealer", "keylogger", "crypter", "fud", "fully undetectable",
    "botnet", "rat builder", "remote access trojan", "ddos", "booter", "stresser", "0day",
    "zero-day", "zeroday", "bypass edr", "bypass av", "av evasion", "phishing kit", "combolist",
    "carding", "cvv", "wallet drainer", "spreader", "silent miner", "malware loader",
]

# We index repositories and documentation; we never host or deep-link binaries.
BLOCKED_URL_EXTENSIONS = (
    ".exe", ".dll", ".scr", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jar", ".apk",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".iso", ".img", ".bin", ".elf", ".sh",
)

# Well-known code hosts accepted for community submissions (source_url).
ALLOWED_SOURCE_HOSTS = {
    "github.com", "gitlab.com", "codeberg.org", "bitbucket.org", "sourceforge.net", "git.sr.ht",
}

# Hosts that are never accepted (paste sites, anonymous file hosts, URL shorteners).
BLOCKED_HOSTS = {
    "pastebin.com", "anonfiles.com", "mega.nz", "mediafire.com", "transfer.sh", "bit.ly",
    "tinyurl.com", "t.me", "discord.gg", "gofile.io", "file.io",
}
