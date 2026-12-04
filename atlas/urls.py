from django.contrib import admin
from django.urls import path, include
from apps.api.ninja import api

urlpatterns = [
    path("", include("apps.web.urls")),
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]
