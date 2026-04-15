"""Publica artículos programados (scheduledPublishAt <= now). Fase 4.2."""
from django.core.management.base import BaseCommand
from content import services


class Command(BaseCommand):
    help = "Publica artículos borrador cuyo scheduledPublishAt ya ha pasado"

    def handle(self, *args, **options):
        count = services.publish_scheduled_articles()
        self.stdout.write(self.style.SUCCESS(f"Publicados {count} artículo(s) programado(s)."))
