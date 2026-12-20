from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("tools/", views.tool_list, name="tool_list"),
    path("tools/inzenden/", views.submit_tool, name="submit"),
    path("tools/<slug:slug>/", views.tool_detail, name="tool_detail"),
    path("tools/<slug:slug>/melden/", views.report_tool, name="report"),
    path("tools/<slug:slug>/beoordelen/", views.rate_tool, name="rate"),
    path("ga-naar/<slug:slug>/<str:kind>/", views.outbound, name="outbound"),
    path("moderatie/", views.moderation_queue, name="moderation_queue"),
    path("moderatie/tool/<slug:slug>/", views.moderate_tool, name="moderate_tool"),
    path("moderatie/melding/<int:pk>/", views.handle_report, name="handle_report"),
]
