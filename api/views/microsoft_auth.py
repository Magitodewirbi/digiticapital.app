"""
Login con Microsoft Entra ID (Azure AD) — OAuth2 authorization code.
Opcional: solo activo si AZURE_AD_ENABLED=true y credenciales configuradas.
"""
import json
import logging
import secrets
import urllib.parse

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.signing import BadSignature, Signer
from django.http import HttpResponseRedirect
from django.views.decorators.csrf import csrf_exempt
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.authtoken.models import Token

logger = logging.getLogger(__name__)
User = get_user_model()
_signer = Signer(salt="digiticapital-microsoft-oauth")

# Debe coincidir con la ruta en api/urls.py y con lo registrado en Azure (mismo host que usa el navegador/proxy).
CALLBACK_PATH = "/api/auth/microsoft/callback/"


def _oauth_redirect_uri(request) -> str:
    """
    URI enviada a Microsoft en authorize y en token. Si AZURE_AD_REDIRECT_URI está vacío en settings,
    se usa el host de esta petición (útil en dev: mismo host que el proxy/Vite → menos AADSTS50011).
    """
    fixed = (getattr(settings, "AZURE_AD_REDIRECT_URI", None) or "").strip()
    if fixed:
        return fixed if fixed.endswith("/") else fixed + "/"
    return request.build_absolute_uri(CALLBACK_PATH)


def _allowed_domain(email: str) -> bool:
    if not email or "@" not in email:
        return False
    domain = email.split("@")[-1].lower().strip()
    allowed = [d.strip().lower() for d in getattr(settings, "ALLOWED_ADMIN_DOMAINS", [])]
    return domain in allowed


def _azure_configured() -> bool:
    return bool(
        getattr(settings, "AZURE_AD_ENABLED", False)
        and getattr(settings, "AZURE_AD_TENANT_ID", "")
        and getattr(settings, "AZURE_AD_CLIENT_ID", "")
        and getattr(settings, "AZURE_AD_CLIENT_SECRET", "")
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def microsoft_start(request):
    """
    GET /api/auth/microsoft/start/
    Devuelve { "auth_url": "..." } para redirigir al usuario a Microsoft.
    """
    if not _azure_configured():
        return Response(
            {"error": "Login con Microsoft no está configurado en el servidor"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    redirect_uri = _oauth_redirect_uri(request)
    # Mismo redirect_uri en authorize y en token; va firmado en state (evita mismatch proxy vs navegador).
    state = _signer.sign(
        json.dumps(
            {"n": secrets.token_hex(16), "ru": redirect_uri},
            separators=(",", ":"),
        )
    )
    tenant = settings.AZURE_AD_TENANT_ID
    client_id = settings.AZURE_AD_CLIENT_ID
    scope = "openid profile email User.Read offline_access"
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": scope,
        "response_mode": "query",
        "state": state,
    }
    auth_url = (
        f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize?"
        + urllib.parse.urlencode(params)
    )
    return Response({"auth_url": auth_url})


@api_view(["GET"])
@permission_classes([AllowAny])
@csrf_exempt
def microsoft_callback(request):
    """
    GET /api/auth/microsoft/callback/?code=...&state=...
    Intercambia el código por tokens, obtiene el email desde Microsoft Graph y emite token DRF.
    Redirige al frontend con ?token=...
    """
    front = getattr(settings, "FRONTEND_URL", "http://localhost:5173").rstrip("/")
    login_path = getattr(settings, "FRONTEND_LOGIN_PATH", "/login")

    def redirect_error(msg: str):
        return HttpResponseRedirect(
            f"{front}{login_path}?error={urllib.parse.quote(msg)}"
        )

    if not _azure_configured():
        return redirect_error("Microsoft no configurado")

    err = request.GET.get("error")
    if err:
        logger.warning("Azure OAuth error: %s", request.GET.get("error_description", err))
        return redirect_error("Error al iniciar sesión con Microsoft")

    code = request.GET.get("code")
    state = request.GET.get("state")
    if not code or not state:
        return redirect_error("Falta código de autorización")

    try:
        raw = _signer.unsign(state)
        state_data = json.loads(raw)
        redirect_uri = state_data.get("ru") or _oauth_redirect_uri(request)
    except (BadSignature, json.JSONDecodeError, TypeError, ValueError):
        logger.warning("Invalid OAuth state")
        return redirect_error("Sesión inválida, intenta de nuevo")

    tenant = settings.AZURE_AD_TENANT_ID
    token_url = f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
    data = {
        "client_id": settings.AZURE_AD_CLIENT_ID,
        "client_secret": settings.AZURE_AD_CLIENT_SECRET,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "scope": "openid profile email User.Read offline_access",
    }
    tr = requests.post(token_url, data=data, timeout=30)
    if tr.status_code != 200:
        logger.error("Token exchange failed: %s %s", tr.status_code, tr.text[:500])
        return redirect_error("No se pudo validar con Microsoft")

    tokens = tr.json()
    access_token = tokens.get("access_token")
    if not access_token:
        return redirect_error("Respuesta inválida de Microsoft")

    gr = requests.get(
        "https://graph.microsoft.com/v1.0/me",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    if gr.status_code != 200:
        logger.error("Graph /me failed: %s", gr.text[:500])
        return redirect_error("No se pudo leer tu perfil de Microsoft")

    profile = gr.json()
    email = (profile.get("mail") or profile.get("userPrincipalName") or "").strip().lower()
    if not email:
        return redirect_error("Microsoft no devolvió un correo")

    if not _allowed_domain(email):
        logger.warning("Microsoft login disallowed domain: %s", email)
        return redirect_error("Dominio de correo no autorizado para el panel")

    user, created = User.objects.get_or_create(
        username=email,
        defaults={
            "email": email,
            "role": User.Role.ADMIN,
            "is_staff": True,
            "is_active": True,
        },
    )
    if created:
        user.set_unusable_password()
        user.save()
    else:
        if not user.is_admin():
            user.role = User.Role.ADMIN
            user.is_staff = True
            user.save(update_fields=["role", "is_staff"])

    token, _ = Token.objects.get_or_create(user=user)
    logger.info("Microsoft login success: %s", email)

    return HttpResponseRedirect(
        f"{front}{login_path}?token={token.key}&provider=microsoft"
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def microsoft_status(request):
    """GET /api/auth/microsoft/status/ — si el login Microsoft está disponible."""
    return Response({"enabled": _azure_configured()})
