"""Rutas API digiticapital.pro."""
from django.urls import path, include
from api.views.auth import dev_password_login_status, login, me
from api.views.microsoft_auth import microsoft_start, microsoft_callback, microsoft_status

urlpatterns = [
    path("auth/dev-password-status/", dev_password_login_status),
    path("auth/login/", login),
    path("auth/me/", me),
    path("auth/microsoft/start/", microsoft_start),
    path("auth/microsoft/callback/", microsoft_callback),
    path("auth/microsoft/status/", microsoft_status),
    path("", include("content.urls")),
]
