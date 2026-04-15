"""
Almacenamiento de imágenes: GCP Cloud Storage o local (dev).
CS-SSD: whitelist MIME, límite tamaño, renombrado seguro.
"""
import uuid
import mimetypes
import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

# Whitelist MIME (CS-SSD: lista de permitidos)
ALLOWED_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"}
MAX_SIZE_BYTES = 5 * 1024 * 1024  # 5MB


def _get_mime(file) -> str:
    """Obtiene MIME real del archivo (no confiar en extensión)."""
    content_type = getattr(file, "content_type", "") or ""
    if content_type in ALLOWED_MIMES:
        return content_type
    # Fallback: leer magic bytes
    try:
        header = file.read(12)
        file.seek(0)
        if header[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if header[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if header[:4] in (b"RIFF",) and header[8:12] == b"WEBP":
            return "image/webp"
        if header[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
    except Exception:
        pass
    return ""


def validate_upload(file) -> tuple[bool, str]:
    """
    Valida archivo según CS-SSD.
    Returns: (ok, error_message)
    """
    if not file or not getattr(file, "read", None):
        return False, "Archivo inválido"
    if file.size > MAX_SIZE_BYTES:
        return False, f"Archivo demasiado grande (máx {MAX_SIZE_BYTES // (1024*1024)}MB)"
    mime = _get_mime(file)
    if mime not in ALLOWED_MIMES:
        return False, "Tipo de archivo no permitido (solo JPEG, PNG, WebP, GIF)"
    return True, ""


def _extension_from_mime(mime: str) -> str:
    return {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }.get(mime, ".jpg")


def save_upload(file, prefix: str, slug_or_id: str) -> str:
    """
    Guarda el archivo. Retorna la URL pública.
    prefix: "hero" | "avatar" | "inline"
    slug_or_id: slug del artículo o id del autor
    """
    ok, err = validate_upload(file)
    if not ok:
        raise ValueError(err)

    mime = _get_mime(file)
    ext = _extension_from_mime(mime)
    # Renombrado seguro (CS-SSD: no usar nombre original)
    safe_name = f"{uuid.uuid4().hex[:12]}{ext}"

    if getattr(settings, "GCS_BUCKET", ""):
        return _save_to_gcp(file, prefix, slug_or_id, safe_name)
    return _save_local(file, prefix, slug_or_id, safe_name)


def _save_local(file, prefix: str, slug_or_id: str, safe_name: str) -> str:
    """Guarda en MEDIA_ROOT (desarrollo)."""
    from django.core.files.storage import default_storage
    media_root = Path(settings.MEDIA_ROOT)
    rel_path = f"blog/{prefix}/{slug_or_id}/{safe_name}"
    full_path = media_root / rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    with open(full_path, "wb") as f:
        for chunk in file.chunks():
            f.write(chunk)
    return f"{settings.MEDIA_URL}blog/{prefix}/{slug_or_id}/{safe_name}"


def _save_to_gcp(file, prefix: str, slug_or_id: str, safe_name: str) -> str:
    """Guarda en Google Cloud Storage."""
    from google.cloud import storage
    client = storage.Client()
    bucket = client.bucket(settings.GCS_BUCKET)
    blob_path = f"blog/{prefix}/{slug_or_id}/{safe_name}"
    blob = bucket.blob(blob_path)
    blob.upload_from_file(file, content_type=getattr(file, "content_type", "image/jpeg"))
    base = settings.GCS_BASE_URL.rstrip("/")
    return f"{base}/{blob_path}" if base else f"https://storage.googleapis.com/{settings.GCS_BUCKET}/{blob_path}"
