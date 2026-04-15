"""
Newsletter con Resend. Fase 4.3.
Envía emails con artículos seleccionados a una lista de destinatarios.
"""
import html
import logging
from django.conf import settings

from content import services

logger = logging.getLogger(__name__)


def _escape_html(s: str) -> str:
    """Escapa HTML para evitar XSS."""
    return html.escape(str(s or "")) if s else ""


def build_newsletter_html(articles: list, subject: str, base_url: str) -> str:
    """
    Construye el HTML del email newsletter.
    articles: lista de dict con title, slug, excerpt
    """
    base = base_url.rstrip("/")
    blocks = [
        f"<h1>{_escape_html(subject)}</h1>",
        "<p>Te compartimos los últimos artículos de nuestro blog:</p>",
    ]
    for a in articles:
        title = _escape_html(a.get("title") or "Sin título")
        slug = _escape_html(a.get("slug") or "")
        excerpt = _escape_html(a.get("excerpt") or "")[:200]
        url = f"{base}/articulo/{slug}" if slug else base
        blocks.append(
            f'<div style="margin: 24px 0; padding: 16px; border: 1px solid #eee; border-radius: 8px;">'
            f'<h2 style="margin: 0 0 8px;"><a href="{url}" style="color: #1d1972;">{title}</a></h2>'
            f'<p style="margin: 0; color: #666;">{excerpt}</p>'
            f'<a href="{url}" style="display: inline-block; margin-top: 8px; color: #6419a8;">Leer más →</a>'
            f"</div>"
        )
    blocks.append(
        f'<p style="margin-top: 24px; color: #999; font-size: 12px;">'
        f'<a href="{base}/blog">Ver todos los artículos</a> · DigitiCapital'
        f"</p>"
    )
    return "<br>".join(blocks)


def send_newsletter(article_slugs: list, recipient_emails: list, subject: str = None) -> tuple[bool, str]:
    """
    Envía newsletter vía Resend.
    Returns: (ok, error_message)
    """
    api_key = getattr(settings, "RESEND_API_KEY", "").strip()
    if not api_key:
        return False, "RESEND_API_KEY no configurada"

    if not article_slugs or not recipient_emails:
        return False, "Se requieren artículos y destinatarios"

    # Validar emails
    emails = []
    for e in recipient_emails:
        e = (e or "").strip()
        if e and "@" in e and len(e) < 150:
            emails.append(e)
    if not emails:
        return False, "No hay emails válidos"

    articles = []
    base_url = getattr(settings, "BLOG_BASE_URL", "https://digiticapital.com")
    from_email = getattr(settings, "NEWSLETTER_FROM_EMAIL", "newsletter@digiticapital.com")

    for slug in article_slugs[:10]:  # máx 10 artículos
        slug = (slug or "").strip()
        if not slug:
            continue
        art = services.get_article_by_slug_public(slug)
        if art:
            articles.append(art)

    if not articles:
        return False, "No se encontraron artículos publicados"

    subj = subject or f"Nuevos artículos de DigitiCapital ({len(articles)})"
    html_body = build_newsletter_html(articles, subj, base_url)

    try:
        import resend
        resend.api_key = api_key

        params = {
            "from": from_email,
            "to": emails,
            "subject": subj,
            "html": html_body,
        }
        r = resend.Emails.send(params)
        logger.info("Newsletter sent by Resend: %s recipients, %s articles", len(emails), len(articles))
        return True, str(getattr(r, "id", "sent"))
    except Exception as e:
        logger.exception("Newsletter send error: %s", e)
        return False, str(e)
