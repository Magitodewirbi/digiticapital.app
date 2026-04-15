"""
Modelo User con campo role para digiticapital.pro.
Solo usuarios con role=admin pueden acceder al panel (verificado en backend).
"""
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Usuario con rol. Solo admin puede acceder al panel."""

    class Role(models.TextChoices):
        EMPRESA = "empresa", "Empresa"
        INVERSIONISTA = "inversionista", "Inversionista"
        ADMIN = "admin", "Administrador"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.EMPRESA,
    )

    def is_admin(self) -> bool:
        return self.role == self.Role.ADMIN
