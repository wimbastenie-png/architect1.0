from django.urls import path

from . import views

app_name = "moderation"

urlpatterns = [
    path("moderatie/beoordelen/", views.review_queue, name="review_queue"),
    path("moderatie/beoordelen/<slug:slug>/", views.vote, name="vote"),
    path("moderatie/bezwaar/<int:pk>/", views.decide_appeal, name="decide_appeal"),
    path("account/bezwaar/<slug:slug>/", views.appeal, name="appeal"),
    path("account/berichten/", views.notifications, name="notifications"),
]
