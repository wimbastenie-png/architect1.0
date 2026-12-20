from django import forms

from .models import ReviewVote


class VoteForm(forms.Form):
    recommendation = forms.ChoiceField(label="Aanbeveling", choices=ReviewVote.Recommendation.choices)
    note = forms.CharField(label="Motivering", max_length=500, min_length=10,
                           help_text="Wat heb je gecontroleerd (officiële bron, licentie, beleid)?")


class AppealForm(forms.Form):
    reason = forms.CharField(
        label="Waarom is de beslissing volgens jou onjuist?", widget=forms.Textarea, min_length=30, max_length=2000,
        help_text="Geef feiten: officiële bron, legitiem gebruik, wat er intussen is aangepast.",
    )


class AppealDecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[("uphold", "Gegrond"), ("deny", "Ongegrond")])
    note = forms.CharField(max_length=500, min_length=5)
