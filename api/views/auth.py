"""
Login y perfil de usuario autenticado.
CS-SSD: rate limiting, respuesta genérica ante credenciales inválidas,
dominio permitido, hash seguro (Django/Argon2).
"""
import logging
from django.conf import settings
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from accounts.models import User

logger = logging.getLogger(__name__)


class LoginRateThrottle(AnonRateThrottle):
    """Rate limit para login (CS-SSD: anti brute-force)."""
    rate = "5/minute"


def _allowed_domain(email: str) -> bool:
    """Verifica que el email esté en un dominio permitido para admin."""
    if not email or "@" not in email:
        return False
    domain = email.split("@")[-1].lower().strip()
    allowed = [d.strip().lower() for d in getattr(settings, "ALLOWED_ADMIN_DOMAINS", [])]
    return domain in allowed


@api_view(["GET"])
@permission_classes([AllowAny])
def dev_password_login_status(request):
    """
    GET /api/auth/dev-password-status/
    Indica si el login por contraseña está permitido (solo DEV_PASSWORD_LOGIN en env).
    """
    return Response({"enabled": getattr(settings, "DEV_PASSWORD_LOGIN", False)})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginRateThrottle])
def login(request):
    """
    POST /api/auth/login/
    Body: { "email": "...", "password": "..." }
    Solo activo si DEV_PASSWORD_LOGIN=true en settings (desarrollo).
    Respuesta genérica ante credenciales inválidas (CS-SSD: evitar enumeración).
    """
    if not getattr(settings, "DEV_PASSWORD_LOGIN", False):
        return Response(
            {"error": "Credenciales inválidas"},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    email = request.data.get("email", "").strip().lower()
    password = request.data.get("password", "")

    if not email or not password:
        return Response(
            {"error": "Credenciales inválidas"},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    # Solo dominios permitidos pueden acceder como admin
    if not _allowed_domain(email):
        logger.warning("Login intent from disallowed domain: %s", email.split("@")[-1] if "@" in email else "invalid")
        return Response(
            {"error": "Credenciales inválidas"},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    user = authenticate(request, username=email, password=password)
    if not user:
        logger.warning("Login failed for email (generic message to client)")
        return Response(
            {"error": "Credenciales inválidas"},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    # Solo usuarios con rol admin pueden acceder al panel
    if not user.is_admin():
        return Response(
            {"error": "Credenciales inválidas"},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    token, _ = Token.objects.get_or_create(user=user)
    logger.info("Login success for admin user: %s", user.email or user.username)

    return Response({
        "token": token.key,
        "user": {
            "id": user.id,
            "email": user.email or user.username,
            "role": user.role,
        },
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    """
    GET /api/auth/me/
    Devuelve el usuario autenticado (campos mínimos).
    """
    u = request.user
    return Response({
        "id": u.id,
        "email": u.email or u.username,
        "role": u.role,
    })
