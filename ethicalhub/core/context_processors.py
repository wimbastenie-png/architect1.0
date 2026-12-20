from django.conf import settings


def site(request):
    return {
        "SITE_NAME": settings.SITE_NAME,
        "ABUSE_CONTACT": settings.ABUSE_CONTACT,
        "TERMS_VERSION": settings.TERMS_VERSION,
        "PRIVACY_CONTACT": settings.PRIVACY_CONTACT,
    }
