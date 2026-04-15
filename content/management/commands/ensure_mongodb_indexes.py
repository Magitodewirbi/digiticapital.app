"""Crea índices en MongoDB para optimizar queries. Ver MONGODB-DEUDA-TECNICA.md."""
from django.core.management.base import BaseCommand
from pymongo import ASCENDING, DESCENDING
from content.mongo import get_collection


class Command(BaseCommand):
    help = "Crea índices en colecciones MongoDB (articles, authors, categories, articlehistory)"

    def handle(self, *args, **options):
        created = []

        # articles
        articles = get_collection("articles")
        articles.create_index("slug", unique=True)
        created.append("articles.slug (unique)")
        articles.create_index([("status", ASCENDING), ("updatedAt", DESCENDING)])
        created.append("articles.status+updatedAt")
        articles.create_index("createdAt")
        created.append("articles.createdAt")
        articles.create_index([("status", ASCENDING), ("scheduledPublishAt", ASCENDING)])
        created.append("articles.status+scheduledPublishAt")

        # articlehistory
        history = get_collection("articlehistory")
        history.create_index([("articleSlug", ASCENDING), ("createdAt", DESCENDING)])
        created.append("articlehistory.articleSlug+createdAt")

        # categories
        categories = get_collection("categories")
        categories.create_index("slug", unique=True)
        created.append("categories.slug (unique)")

        # authors
        authors = get_collection("authors")
        authors.create_index("name")
        created.append("authors.name")

        for idx in created:
            self.stdout.write(f"  {idx}")
        self.stdout.write(self.style.SUCCESS("Índices creados correctamente."))
