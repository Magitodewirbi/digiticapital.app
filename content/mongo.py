"""
Conexión MongoDB para content (articles, authors, categories).
Usa PyMongo directamente (no Django ORM).
"""
from pymongo import MongoClient
from django.conf import settings

_client = None


def get_db():
    """Obtiene la base de datos MongoDB."""
    global _client
    if _client is None:
        _client = MongoClient(settings.MONGODB_URI)
    return _client[settings.MONGODB_DB]


def get_collection(name: str):
    """Obtiene una colección por nombre."""
    return get_db()[name]
