from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.validators import RegexValidator

TERMS_LABEL = "Ik heb de gebruiksvoorwaarden en het inhoudsbeleid gelezen en ga ermee akkoord."
AUTHORIZATION_LABEL = (
    "Ik gebruik tools van dit platform uitsluitend op systemen die van mij zijn of waarvoor ik "
    "vooraf uitdrukkelijke (bij voorkeur schriftelijke) toestemming van de eigenaar heb."
)
AGE_LABEL = "Ik ben 16 jaar of ouder."


class SignupForm(UserCreationForm):
    username = forms.CharField(
        label="Gebruikersnaam",
        min_length=3,
        max_length=30,
        validators=[RegexValidator(r"^[A-Za-z0-9_.-]+$", "Alleen letters, cijfers, punt, streepje en underscore.")],
    )
    email = forms.EmailField(label="E-mail (optioneel, voor wachtwoordherstel)", required=False)
    accept_terms = forms.BooleanField(label=TERMS_LABEL, required=True)
    confirm_authorization = forms.BooleanField(label=AUTHORIZATION_LABEL, required=True)
    confirm_age = forms.BooleanField(label=AGE_LABEL, required=True)
    # Honeypot: hidden for humans via CSS; bots tend to fill every field.
    website = forms.CharField(required=False, label="Laat dit veld leeg", widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}))

    class Meta:
        model = User
        fields = ("username", "email")

    def clean_username(self):
        username = self.cleaned_data["username"]
        # Reserved for anonymised accounts (accounts/data.py).
        if username.lower().startswith("verwijderd-"):
            raise forms.ValidationError("Deze gebruikersnaam is niet toegestaan.")
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Deze gebruikersnaam is al in gebruik.")
        return username

    def clean_website(self):
        if self.cleaned_data.get("website"):
            raise forms.ValidationError("Ongeldige invoer.")
        return ""


class AcceptTermsForm(forms.Form):
    accept_terms = forms.BooleanField(label=TERMS_LABEL, required=True)
    confirm_authorization = forms.BooleanField(label=AUTHORIZATION_LABEL, required=True)
