import re

from django import forms
from django.utils.text import slugify

from .models import Category, License, Rating, Report, Tool
from .screening import validate_public_url

TAG_RE = re.compile(r"^[a-z0-9][a-z0-9 +#.-]{0,29}$")


class SearchForm(forms.Form):
    q = forms.CharField(label="Zoeken", required=False, max_length=100)
    category = forms.ModelChoiceField(Category.objects.all(), label="Categorie", required=False, to_field_name="slug", empty_label="Alle categorieën")
    level = forms.ChoiceField(label="Niveau", required=False, choices=[("", "Alle niveaus"), *Tool.Level.choices])
    tag = forms.SlugField(label="Tag", required=False, max_length=40)
    open_source = forms.BooleanField(label="Alleen open source", required=False)
    sort = forms.ChoiceField(label="Sorteren", required=False, choices=[("", "Relevantie / naam"), ("name", "Naam"), ("rating", "Beoordeling"), ("new", "Nieuwste")])


class ToolSubmissionForm(forms.Form):
    name = forms.CharField(label="Naam van de tool", max_length=100)
    category = forms.ModelChoiceField(Category.objects.all(), label="Categorie")
    license = forms.ModelChoiceField(License.objects.all(), label="Licentie", required=False, empty_label="Onbekend / andere")
    level = forms.ChoiceField(label="Niveau", choices=Tool.Level.choices)
    platforms = forms.CharField(label="Platformen", max_length=100, required=False, help_text="bv. Linux, Windows, macOS")
    tags = forms.CharField(label="Tags", max_length=200, required=False, help_text="Kommagescheiden, maximaal 8")
    summary = forms.CharField(label="Korte omschrijving", max_length=200, min_length=20)
    purpose = forms.CharField(label="Doel en legitiem gebruik", widget=forms.Textarea, min_length=50, max_length=4000)
    legal_notes = forms.CharField(label="Juridische kanttekeningen", widget=forms.Textarea, min_length=20, max_length=3000)
    install_instructions = forms.CharField(label="Installatie-instructies", widget=forms.Textarea, min_length=20, max_length=4000)
    practice_environment = forms.CharField(label="Veilige oefenomgeving", widget=forms.Textarea, min_length=20, max_length=2000)
    disclosure_context = forms.CharField(
        label="Responsible-disclosure-context", widget=forms.Textarea, required=False, max_length=3000,
        help_text="Verplicht voor gevoelige categorieën: welke kwetsbaarheden, gepatcht sinds wanneer, CVE/advisory-links.",
    )
    source_url = forms.URLField(label="Officiële repository (https)", max_length=300, assume_scheme="https")
    homepage_url = forms.URLField(label="Officiële website", max_length=300, required=False, assume_scheme="https")
    docs_url = forms.URLField(label="Documentatie", max_length=300, required=False, assume_scheme="https")
    confirm_policy = forms.BooleanField(label="Deze tool valt niet onder de geweigerde categorieën van het inhoudsbeleid.")
    confirm_official = forms.BooleanField(label="De links wijzen naar de officiële bron van het project, niet naar een kopie of herverpakte versie.")

    def clean_source_url(self):
        return validate_public_url(self.cleaned_data["source_url"], require_code_host=True)

    def clean_homepage_url(self):
        return validate_public_url(self.cleaned_data.get("homepage_url", ""))

    def clean_docs_url(self):
        return validate_public_url(self.cleaned_data.get("docs_url", ""))

    def clean_tags(self):
        raw = [t.strip().lower() for t in self.cleaned_data.get("tags", "").split(",") if t.strip()]
        tags = list(dict.fromkeys(raw))
        if len(tags) > 8:
            raise forms.ValidationError("Maximaal 8 tags.")
        for t in tags:
            if not TAG_RE.match(t) or not slugify(t):
                raise forms.ValidationError(f"Ongeldige tag: {t!r}")
        return tags

    def clean(self):
        data = super().clean()
        category, context = data.get("category"), (data.get("disclosure_context") or "").strip()
        if category and category.requires_disclosure_context and len(context) < 30:
            self.add_error("disclosure_context", "Beschrijf de disclosure-context (minstens 30 tekens) voor deze categorie.")
        name, source = data.get("name"), data.get("source_url")
        if name and Tool.objects.filter(name__iexact=name).exclude(status=Tool.Status.REJECTED).exists():
            self.add_error("name", "Deze tool staat al in de catalogus of wacht op moderatie.")
        if source and Tool.objects.filter(source_url__iexact=source.rstrip("/")).exists():
            self.add_error("source_url", "Deze repository is al ingezonden.")
        if source:
            data["source_url"] = source.rstrip("/")
        return data


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ["reason", "details"]
        labels = {"reason": "Reden", "details": "Toelichting"}
        widgets = {"details": forms.Textarea(attrs={"rows": 4})}

    def clean_details(self):
        details = self.cleaned_data["details"].strip()
        if len(details) < 10:
            raise forms.ValidationError("Geef een korte toelichting (minstens 10 tekens).")
        return details


class RatingForm(forms.ModelForm):
    score = forms.TypedChoiceField(label="Score", coerce=int, choices=[(i, f"{i} ★") for i in range(5, 0, -1)])

    class Meta:
        model = Rating
        fields = ["score", "comment"]
        labels = {"comment": "Korte reactie (optioneel)"}


class ModerationForm(forms.Form):
    action = forms.ChoiceField(choices=[("approve", "Goedkeuren"), ("reject", "Weigeren"), ("hide", "Verbergen"), ("restore", "Herstellen"), ("source_ok", "Bron akkoord")])
    note = forms.CharField(max_length=500, required=False)


class ReportHandlingForm(forms.Form):
    decision = forms.ChoiceField(choices=[("resolve", "Opgelost"), ("dismiss", "Afwijzen")])
    note = forms.CharField(max_length=500, required=False)
