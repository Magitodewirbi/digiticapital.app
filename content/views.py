"""
APIs para articles, authors, categories.
CS-SSD: requireAdmin en todas las rutas, validación server-side, respuestas mínimas.
"""
import re
import logging
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from api.permissions import IsAdminUser
from content import services
from content.newsletter import send_newsletter
from content.storage import save_upload, validate_upload
from content import newsletter as newsletter_svc

logger = logging.getLogger(__name__)


# --- Dashboard ---

@api_view(["GET"])
@permission_classes([IsAdminUser])
def dashboard_view(request):
    """Métricas del dashboard: stats, by_month (gráficos), y artículos recientes."""
    stats = services.get_dashboard_stats()
    by_month = services.get_articles_by_month(months=6)
    recent = services.get_recent_articles(limit=5)
    return Response({"stats": stats, "by_month": by_month, "recent": recent})


# Validación: slug solo alfanumérico y guiones
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TITLE_MAX = 300
EXCERPT_MAX = 500
META_TITLE_MAX = 70
META_DESC_MAX = 160


def _validate_slug(slug: str) -> bool:
    if not slug or len(slug) > 100:
        return False
    return bool(SLUG_RE.match(slug))


def _validate_article_create(data: dict) -> tuple[bool, str]:
    """Validación server-side para crear artículo."""
    title = (data.get("title") or "").strip()
    slug = (data.get("slug") or "").strip().lower()
    if not title:
        return False, "title es obligatorio"
    if not slug:
        return False, "slug es obligatorio"
    if not _validate_slug(slug):
        return False, "slug inválido (solo minúsculas, números y guiones)"
    if len(title) > TITLE_MAX:
        return False, f"title máximo {TITLE_MAX} caracteres"
    excerpt = (data.get("excerpt") or "")
    if len(excerpt) > EXCERPT_MAX:
        return False, f"excerpt máximo {EXCERPT_MAX} caracteres"
    status_val = data.get("status", "draft")
    if status_val not in ("draft", "published", "archived"):
        return False, "status inválido"
    return True, ""


def _validate_article_update(data: dict, partial=True) -> tuple[bool, str]:
    """Validación para actualizar artículo."""
    if "title" in data:
        t = (data.get("title") or "").strip()
        if not t and not partial:
            return False, "title es obligatorio"
        if len(t) > TITLE_MAX:
            return False, f"title máximo {TITLE_MAX} caracteres"
    if "slug" in data:
        s = (data.get("slug") or "").strip().lower()
        if s and not _validate_slug(s):
            return False, "slug inválido"
    if "excerpt" in data:
        if len((data.get("excerpt") or "")) > EXCERPT_MAX:
            return False, f"excerpt máximo {EXCERPT_MAX} caracteres"
    if "status" in data:
        if data["status"] not in ("draft", "published", "archived"):
            return False, "status inválido"
    return True, ""


def _validate_author(data: dict, partial=False) -> tuple[bool, str]:
    name = (data.get("name") or "").strip()
    if not partial and not name:
        return False, "name es obligatorio"
    if name and len(name) > 150:
        return False, "name máximo 150 caracteres"
    return True, ""


# --- Articles ---

@api_view(["GET", "POST"])
@permission_classes([IsAdminUser])
def article_list_create(request):
    if request.method == "GET":
        status_filter = request.query_params.get("status", "").strip()
        category = request.query_params.get("category", "").strip()
        search = request.query_params.get("search", "").strip()
        limit = min(int(request.query_params.get("limit", 50) or 50), 100)
        skip = max(0, int(request.query_params.get("skip", 0) or 0))
        items = services.list_articles(
            status=status_filter or None,
            category=category or None,
            limit=limit,
            skip=skip,
            search=search or None,
        )
        return Response({"articles": items})

    if request.method == "POST":
        ok, err = _validate_article_create(request.data)
        if not ok:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
        slug = (request.data.get("slug") or "").strip().lower()
        existing = services.get_article_by_slug(slug)
        if existing:
            return Response({"error": "Ya existe un artículo con ese slug"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            art = services.create_article(request.data, request.user.id)
            services.save_article_history(
                slug, "created", request.user.id,
                getattr(request.user, "email", "") or str(request.user.id)
            )
            logger.info("Article created by %s: %s", request.user.email, slug)
            return Response(art, status=status.HTTP_201_CREATED)
        except Exception as e:
            logger.exception("Article create error")
            return Response({"error": "Error al crear artículo"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAdminUser])
def article_detail(request, slug):
    art = services.get_article_by_slug(slug)
    if not art:
        return Response({"error": "Artículo no encontrado"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        return Response(art)

    if request.method in ("PUT", "PATCH"):
        data = request.data
        partial = request.method == "PATCH"
        ok, err = _validate_article_update(data, partial=partial)
        if not ok:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
        new_slug = (data.get("slug") or slug).strip().lower()
        if new_slug != slug:
            existing = services.get_article_by_slug(new_slug)
            if existing:
                return Response({"error": "Ya existe un artículo con ese slug"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            services.save_article_history(
                slug, "updated", request.user.id,
                getattr(request.user, "email", "") or str(request.user.id),
                old_doc=art, new_data=data
            )
            updated = services.update_article(slug, data, request.user.id)
            logger.info("Article updated by %s: %s", request.user.email, slug)
            return Response(updated)
        except Exception:
            logger.exception("Article update error")
            return Response({"error": "Error al actualizar artículo"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if request.method == "DELETE":
        soft = request.query_params.get("soft", "true").lower() != "false"
        try:
            if soft:
                services.save_article_history(
                    slug, "archived", request.user.id,
                    getattr(request.user, "email", "") or str(request.user.id)
                )
                services.update_article(slug, {"status": "archived"}, request.user.id)
            else:
                services.save_article_history(
                    slug, "deleted", request.user.id,
                    getattr(request.user, "email", "") or str(request.user.id)
                )
                services.delete_article(slug, soft=False)
            logger.info("Article deleted by %s: %s (soft=%s)", request.user.email, slug, soft)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            logger.exception("Article delete error")
            return Response({"error": "Error al eliminar artículo"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    return Response({"error": "Método no permitido"}, status=status.HTTP_405_METHOD_NOT_ALLOWED)


@api_view(["GET"])
@permission_classes([IsAdminUser])
def article_history(request, slug):
    """Historial de cambios de un artículo (Fase 2.2)."""
    art = services.get_article_by_slug(slug)
    if not art:
        return Response({"error": "Artículo no encontrado"}, status=status.HTTP_404_NOT_FOUND)
    limit = min(int(request.query_params.get("limit", 30) or 30), 100)
    entries = services.list_article_history(slug, limit=limit)
    return Response({"history": entries})


@api_view(["GET"])
@permission_classes([IsAdminUser])
def article_export(request, slug):
    """Exporta artículo como JSON o Markdown. Fase 4.4."""
    import json
    art = services.get_article_by_slug(slug)
    if not art:
        return Response({"error": "Artículo no encontrado"}, status=status.HTTP_404_NOT_FOUND)
    fmt = (request.query_params.get("format") or "json").strip().lower()
    if fmt == "markdown":
        lines = [
            "---",
            f"title: \"{_escape_yaml(art.get('title') or '')}\"",
            f"slug: \"{art.get('slug') or ''}\"",
            f"status: {art.get('status') or 'draft'}",
            f"category: \"{_escape_yaml(art.get('category') or '')}\"",
        ]
        if art.get("metaTitle"):
            lines.append(f"metaTitle: \"{_escape_yaml(art['metaTitle'])}\"")
        if art.get("metaDescription"):
            lines.append(f"metaDescription: \"{_escape_yaml(art['metaDescription'])}\"")
        if art.get("tags"):
            lines.append(f"tags: {json.dumps(art['tags'])}")
        lines.append("---")
        lines.append("")
        if art.get("excerpt"):
            lines.append(art["excerpt"])
            lines.append("")
        lines.append(art.get("content") or "")
        body = "\n".join(lines)
        from django.http import HttpResponse
        r = HttpResponse(body, content_type="text/markdown; charset=utf-8")
        r["Content-Disposition"] = f'attachment; filename="{slug}.md"'
        return r
    # JSON (default)
    from django.http import HttpResponse
    body = json.dumps(art, ensure_ascii=False, indent=2)
    r = HttpResponse(body, content_type="application/json")
    r["Content-Disposition"] = f'attachment; filename="{slug}.json"'
    return r


def _escape_yaml(s):
    """Escapa string para YAML."""
    return str(s).replace("\\", "\\\\").replace('"', '\\"')


# --- Authors ---

@api_view(["GET", "POST"])
@permission_classes([IsAdminUser])
def author_list_create(request):
    if request.method == "GET":
        active_only = request.query_params.get("active", "false").lower() == "true"
        items = services.list_authors(active_only=active_only)
        return Response({"authors": items})

    if request.method == "POST":
        ok, err = _validate_author(request.data)
        if not ok:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
        try:
            author = services.create_author(request.data)
            logger.info("Author created by %s: %s", request.user.email, request.data.get("name"))
            return Response(author, status=status.HTTP_201_CREATED)
        except Exception:
            logger.exception("Author create error")
            return Response({"error": "Error al crear autor"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["GET", "PUT", "PATCH", "DELETE"])
@permission_classes([IsAdminUser])
def author_detail(request, author_id):
    author = services.get_author(author_id)
    if not author:
        return Response({"error": "Autor no encontrado"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "GET":
        return Response(author)

    if request.method in ("PUT", "PATCH"):
        ok, err = _validate_author(request.data, partial=(request.method == "PATCH"))
        if not ok:
            return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
        try:
            updated = services.update_author(author_id, request.data)
            logger.info("Author updated by %s: %s", request.user.email, author_id)
            return Response(updated)
        except Exception:
            logger.exception("Author update error")
            return Response({"error": "Error al actualizar autor"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if request.method == "DELETE":
        try:
            services.delete_author(author_id)
            logger.info("Author deleted by %s: %s", request.user.email, author_id)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception:
            logger.exception("Author delete error")
            return Response({"error": "Error al eliminar autor"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# --- Blog público (Fase 3) — sin auth ---

@api_view(["GET"])
def public_article_list(request):
    """Lista artículos publicados. Consumible por blog público."""
    category = request.query_params.get("category", "").strip() or None
    limit = min(int(request.query_params.get("limit", 20) or 20), 50)
    skip = max(0, int(request.query_params.get("skip", 0) or 0))
    items = services.list_articles(status="published", category=category, limit=limit, skip=skip)
    return Response({"articles": items})


@api_view(["GET"])
def public_article_detail(request, slug):
    """Detalle de artículo publicado. 404 si no publicado."""
    art = services.get_article_by_slug_public(slug)
    if not art:
        return Response({"error": "Artículo no encontrado"}, status=status.HTTP_404_NOT_FOUND)
    # Resolver autor si existe
    if art.get("authorId"):
        author = services.get_author(art["authorId"])
        art = {**art, "author": author}
    return Response(art)


# --- Categories ---

@api_view(["GET"])
@permission_classes([IsAdminUser])
def category_list(request):
    items = services.list_categories()
    return Response({"categories": items})


# --- Upload imágenes ---


def _upload_error_message(exc):
    """Traduce excepciones de upload a mensajes claros para el usuario."""
    err_str = str(exc).lower()
    exc_name = type(exc).__name__

    # GCP / Google Cloud
    if "DefaultCredentialsError" in exc_name or "could not automatically determine" in err_str:
        return "Credenciales de GCP no configuradas. Revisa GOOGLE_APPLICATION_CREDENTIALS en .env"
    if "Forbidden" in exc_name or "403" in err_str or "forbidden" in err_str or "permission denied" in err_str:
        return (
            "Sin permisos para subir al bucket de GCP. "
            "GCP Console → Cloud Storage → tu bucket → Permissions → Grant access → "
            "añade el email del Service Account (del JSON, ej. ...@wirbi-391801.iam.gserviceaccount.com) "
            "con rol Storage Object Admin. Ver GCP-BUCKET-SETUP.md sección 4."
        )
    if "NotFound" in exc_name or "404" in err_str or "not found" in err_str:
        return "Bucket de GCP no encontrado. Revisa GCS_BUCKET en .env"
    if "invalid" in err_str and "credentials" in err_str:
        return "Credenciales de GCP inválidas o expiradas. Genera un nuevo JSON del Service Account"
    if "connection" in err_str or "timeout" in err_str or "network" in err_str:
        return "Error de conexión con GCP. Revisa tu conexión a internet"
    if "no such file" in err_str or "file not found" in err_str:
        return "Ruta de credenciales incorrecta. Revisa GOOGLE_APPLICATION_CREDENTIALS"

    # Validación de archivo
    if "file" in err_str and ("size" in err_str or "large" in err_str):
        return "Imagen demasiado grande (máx 5MB)"
    if "mime" in err_str or "type" in err_str or "format" in err_str or "permitido" in err_str:
        return "Formato de imagen no permitido (solo JPEG, PNG, WebP, GIF)"

    # Mensaje directo del error
    return str(exc) or "Error al subir imagen"


@api_view(["POST"])
@permission_classes([IsAdminUser])
def upload_image(request):
    """
    POST /api/upload/
    FormData: file, type=hero|avatar|inline, slug_or_id
    Retorna: { "url": "..." }
    """
    file = request.FILES.get("file")
    upload_type = (request.data.get("type") or request.POST.get("type") or "").strip().lower()
    slug_or_id = (request.data.get("slug_or_id") or request.POST.get("slug_or_id") or "").strip()

    if not file:
        return Response({"error": "Falta el archivo"}, status=status.HTTP_400_BAD_REQUEST)
    if upload_type not in ("hero", "avatar", "inline"):
        return Response({"error": "type debe ser hero, avatar o inline"}, status=status.HTTP_400_BAD_REQUEST)
    if not slug_or_id or len(slug_or_id) > 100:
        return Response({"error": "slug_or_id inválido"}, status=status.HTTP_400_BAD_REQUEST)

    safe_id = "".join(c for c in slug_or_id if c.isalnum() or c in "-_.")
    if not safe_id:
        return Response({"error": "slug_or_id inválido"}, status=status.HTTP_400_BAD_REQUEST)

    ok, err = validate_upload(file)
    if not ok:
        return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)

    try:
        url = save_upload(file, upload_type, safe_id)
        logger.info("Image uploaded by %s: %s/%s", request.user.email, upload_type, safe_id)
        return Response({"url": url})
    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        logger.exception("Upload error: %s", e)
        msg = _upload_error_message(e)
        return Response({"error": msg}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# --- Newsletter (Fase 4.3) ---

@api_view(["POST"])
@permission_classes([IsAdminUser])
def newsletter_send(request):
    """
    POST /api/newsletter/send/
    Body: { articleSlugs: [...], recipientEmails: [...], subject?: string }
    """
    slugs = request.data.get("articleSlugs") or []
    emails_raw = request.data.get("recipientEmails") or []
    subject = (request.data.get("subject") or "").strip() or None

    if not isinstance(slugs, list):
        slugs = [s.strip() for s in str(slugs or "").replace(";", ",").split(",") if s.strip()]
    else:
        slugs = [str(s).strip() for s in slugs if s]

    if not isinstance(emails_raw, list):
        emails_raw = [e.strip() for e in str(emails_raw or "").replace(";", ",").replace("\n", ",").split(",") if e.strip()]
    else:
        emails_raw = [str(e).strip() for e in emails_raw if e]

    if not slugs:
        return Response({"error": "Selecciona al menos un artículo"}, status=status.HTTP_400_BAD_REQUEST)
    if not emails_raw:
        return Response({"error": "Indica al menos un destinatario"}, status=status.HTTP_400_BAD_REQUEST)

    from content.newsletter import send_newsletter
    ok, err = send_newsletter(
        slugs, emails_raw, subject
    )
    if not ok:
        return Response({"error": err}, status=status.HTTP_400_BAD_REQUEST)
    logger.info("Newsletter sent by %s to %s recipients", request.user.email, len(emails_raw))
    return Response({"ok": True, "message": "Newsletter enviado"})


