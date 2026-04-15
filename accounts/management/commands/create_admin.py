"""Crea usuario admin con email @wirbi.com o @digiticapital.com."""
import os
from django.core.management.base import BaseCommand
from django.conf import settings
from accounts.models import User


class Command(BaseCommand):
    help = "Crea usuario admin. Uso: python manage.py create_admin email@wirbi.com password123"

    def add_arguments(self, parser):
        parser.add_argument("email", type=str)
        parser.add_argument("password", type=str)

    def handle(self, *args, **options):
        email = (options["email"] or "").strip().lower()
        password = options["password"]
        if not email or "@" not in email:
            self.stderr.write("Email inválido.")
            return
        domain = email.split("@")[-1]
        allowed = getattr(settings, "ALLOWED_ADMIN_DOMAINS", [])
        if domain not in [d.strip().lower() for d in allowed]:
            self.stderr.write(f"Dominio {domain} no permitido. Permitidos: {allowed}")
            return
        if User.objects.filter(email=email).exists():
            self.stdout.write("Usuario ya existe.")
            return
        user = User.objects.create_user(
            username=email,
            email=email,
            password=password,
            role=User.Role.ADMIN,
        )
        self.stdout.write(self.style.SUCCESS(f"Admin creado: {email}"))
