"""Restablece la contraseña de un usuario admin."""
from django.core.management.base import BaseCommand
from django.conf import settings
from accounts.models import User


class Command(BaseCommand):
    help = "Restablece contraseña de admin. Uso: python manage.py set_admin_password email@wirbi.com NuevaContraseña123"

    def add_arguments(self, parser):
        parser.add_argument("email", type=str)
        parser.add_argument("password", type=str)

    def handle(self, *args, **options):
        email = (options["email"] or "").strip().lower()
        password = options["password"]

        if not email or "@" not in email:
            self.stderr.write("Email inválido.")
            return
        if not password or len(password) < 6:
            self.stderr.write("La contraseña debe tener al menos 6 caracteres.")
            return

        domain = email.split("@")[-1]
        allowed = [d.strip().lower() for d in getattr(settings, "ALLOWED_ADMIN_DOMAINS", [])]
        if domain not in allowed:
            self.stderr.write(f"Dominio {domain} no permitido. Permitidos: {allowed}")
            return

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            self.stderr.write(f"No existe usuario con email {email}. Usa create_admin para crear uno.")
            return

        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Contraseña actualizada para {email}"))
