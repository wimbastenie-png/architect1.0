from django.urls import path

from . import views

app_name = "learning"

urlpatterns = [
    path("", views.path_list, name="path_list"),
    path("<slug:slug>/", views.path_detail, name="path_detail"),
    path("<slug:slug>/stap/<int:step_id>/", views.toggle_step, name="toggle_step"),
]
