from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("shipments/", include("shipments.urls")),
    path("", lambda request: redirect("accounts/login/"), name="home"),
]