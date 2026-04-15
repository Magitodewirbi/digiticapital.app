"""Seed inicial: categorías, autor por defecto."""
from django.core.management.base import BaseCommand
from content.mongo import get_collection
from datetime import datetime


class Command(BaseCommand):
    help = "Crea categorías y autor por defecto en MongoDB"

    def handle(self, *args, **options):
        db = get_collection("categories").database
        cats = db["categories"]
        authors = db["authors"]

        categories = [
            {"name": "Factoring", "slug": "factoring", "createdAt": datetime.utcnow()},
            {"name": "Finanzas", "slug": "finanzas", "createdAt": datetime.utcnow()},
            {"name": "Inversión", "slug": "inversion", "createdAt": datetime.utcnow()},
            {"name": "Tecnología", "slug": "tecnologia", "createdAt": datetime.utcnow()},
            {"name": "Educación", "slug": "educacion", "createdAt": datetime.utcnow()},
        ]
        for c in categories:
            if not cats.find_one({"slug": c["slug"]}):
                cats.insert_one(c)
                self.stdout.write(f"Categoría creada: {c['name']}")

        default_author = {
            "name": "Equipo DigitiCapital",
            "bio": "Equipo editorial de DigitiCapital.",
            "avatarUrl": "",
            "email": "",
            "active": True,
            "createdAt": datetime.utcnow(),
            "updatedAt": datetime.utcnow(),
        }
        if not authors.find_one({"name": default_author["name"]}):
            authors.insert_one(default_author)
            self.stdout.write("Autor por defecto creado: Equipo DigitiCapital")

        self.stdout.write(self.style.SUCCESS("Seed completado."))
