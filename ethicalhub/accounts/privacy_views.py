"""'Mijn gegevens': export, e-mail change and account deletion (GDPR art. 15, 16, 17, 20)."""

import json

from django import forms
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.ratelimit import rate_limit

from . import twofactor
from .data import anonymize_user, export_user_data


class EmailForm(forms.Form):
    email = forms.EmailField(label="Nieuw e-mailadres", required=False, max_length=254,
                             help_text="Leeg laten om je e-mailadres te verwijderen (wachtwoordherstel werkt dan niet).")
    password = forms.CharField(label="Huidig wachtwoord", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class DeleteForm(forms.Form):
    password = forms.CharField(label="Wachtwoord", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    code = forms.CharField(label="Code uit je authenticator-app of herstelcode", required=False, max_length=20)
    confirm = forms.BooleanField(label="Ik begrijp dat dit definitief is en niet ongedaan kan worden gemaakt.")


def _notify(user, message):
    from moderation.services import notify

    notify(user, message, "/account/gegevens/")


def _delete_form(request, data=None):
    form = DeleteForm(data, prefix="delete")
    if not twofactor.is_enabled(request.user):
        del form.fields["code"]
    return form


@login_required
def my_data(request, email_form=None, delete_form=None):
    return render(request, "accounts/my_data.html", {
        "email_form": email_form or EmailForm(initial={"email": request.user.email}, prefix="email"),
        "delete_form": delete_form or _delete_form(request),
        "is_superuser": request.user.is_superuser,
    })


@login_required
@require_POST
@rate_limit("export")
def export(request):
    data = export_user_data(request.user)
    body = json.dumps(data, indent=2, ensure_ascii=False)
    response = HttpResponse(body, content_type="application/json; charset=utf-8")
    filename = f"ethicalhub-gegevens-{request.user.pk}-{timezone.now():%Y%m%d}.json"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
@require_POST
@rate_limit("account")
def change_email(request):
    form = EmailForm(request.POST, prefix="email")
    if not form.is_valid():
        return my_data(request, email_form=form)
    if not request.user.check_password(form.cleaned_data["password"]):
        form.add_error("password", "Wachtwoord onjuist.")
        return my_data(request, email_form=form)
    email = form.cleaned_data["email"]
    request.user.email = email
    request.user.save(update_fields=["email"])
    _notify(request.user, "Je e-mailadres is gewijzigd. Was jij dit niet? Wijzig meteen je wachtwoord.")
    messages.success(request, "Je e-mailadres is bijgewerkt." if email else "Je e-mailadres is verwijderd.")
    return redirect("accounts:my_data")


@login_required
@require_POST
@rate_limit("account")
def delete_account(request):
    user = request.user
    if user.is_superuser:
        messages.error(request, "Een superuser kan zichzelf niet verwijderen. Laat een andere beheerder dit doen.")
        return redirect("accounts:my_data")
    form = _delete_form(request, request.POST)
    if not form.is_valid():
        return my_data(request, delete_form=form)
    if not user.check_password(form.cleaned_data["password"]):
        form.add_error("password", "Wachtwoord onjuist.")
        return my_data(request, delete_form=form)
    if twofactor.is_enabled(user) and not twofactor.check_code(user, form.cleaned_data.get("code", "")):
        form.add_error("code", "Geef een geldige code.")
        return my_data(request, delete_form=form)
    anonymize_user(user)
    logout(request)
    messages.success(request, "Je account is verwijderd. Gegevens die nodig zijn als bewijs bij misbruik bewaren we zonder je naam.")
    return redirect("core:home")
