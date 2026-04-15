"""
Servicios MongoDB para articles, authors, categories.
Usa queries parametrizadas (CS-SSD: prevención inyección NoSQL).
"""
from datetime import datetime
from bson import ObjectId
from content.mongo import get_collection


def _serialize_doc(doc):
    """Convierte ObjectId y datetime a string para JSON."""
    if doc is None:
        return None
    out = dict(doc)
    if "_id" in out:
        out["id"] = str(out.pop("_id"))
    for k, v in out.items():
        if isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, ObjectId):
            out[k] = str(v)
    return out


def _parse_datetime(value):
    """Convierte string ISO a datetime UTC. None si inválido."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        s = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo:
            dt = dt.astimezone().__class__.utcnow().__self__ or dt.replace(tzinfo=None)
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except Exception:
        return None


# --- Authors ---

def list_authors(active_only=False):
    col = get_collection("authors")
    q = {}
    if active_only:
        q["active"] = True
    return [_serialize_doc(d) for d in col.find(q).sort("name", 1)]


def get_author(author_id: str):
    try:
        oid = ObjectId(author_id)
    except Exception:
        return None
    doc = get_collection("authors").find_one({"_id": oid})
    return _serialize_doc(doc)


def create_author(data: dict):
    col = get_collection("authors")
    doc = {
        "name": data.get("name", ""),
        "bio": data.get("bio", ""),
        "avatarUrl": data.get("avatarUrl", ""),
        "email": data.get("email", ""),
        "active": data.get("active", True),
        "createdAt": datetime.utcnow(),
        "updatedAt": datetime.utcnow(),
    }
    r = col.insert_one(doc)
    doc["_id"] = r.inserted_id
    return _serialize_doc(doc)


def update_author(author_id: str, data: dict):
    try:
        oid = ObjectId(author_id)
    except Exception:
        return None
    col = get_collection("authors")
    updates = {"updatedAt": datetime.utcnow()}
    for k in ("name", "bio", "avatarUrl", "email", "active"):
        if k in data:
            updates[k] = data[k]
    r = col.find_one_and_update(
        {"_id": oid},
        {"$set": updates},
        return_document=True,
    )
    return _serialize_doc(r)


def delete_author(author_id: str):
    try:
        oid = ObjectId(author_id)
    except Exception:
        return False
    r = get_collection("authors").delete_one({"_id": oid})
    return r.deleted_count > 0


# --- Categories ---

def list_categories():
    col = get_collection("categories")
    return [_serialize_doc(d) for d in col.find().sort("name", 1)]


def get_category_by_slug(slug: str):
    return get_collection("categories").find_one({"slug": slug})


# --- Articles ---

def list_articles(status=None, category=None, limit=50, skip=0, search=None):
    col = get_collection("articles")
    q = {}
    if status:
        q["status"] = status
    if category:
        q["category"] = category
    if search and search.strip():
        q["$or"] = [
            {"title": {"$regex": search.strip(), "$options": "i"}},
            {"slug": {"$regex": search.strip(), "$options": "i"}},
        ]
    cursor = col.find(q).sort("updatedAt", -1).skip(skip).limit(limit)
    return [_serialize_doc(d) for d in cursor]


def get_article_by_slug(slug: str):
    doc = get_collection("articles").find_one({"slug": slug})
    return _serialize_doc(doc)


def get_article_by_slug_public(slug: str):
    """Solo devuelve artículo si está publicado. Fase 3 blog público."""
    doc = get_collection("articles").find_one({"slug": slug, "status": "published"})
    return _serialize_doc(doc)


def create_article(data: dict, user_id: int):
    col = get_collection("articles")
    doc = {
        "title": data.get("title", ""),
        "slug": data.get("slug", ""),
        "excerpt": data.get("excerpt", ""),
        "content": data.get("content", ""),
        "category": data.get("category", ""),
        "authorId": data.get("authorId"),
        "heroImageUrl": data.get("heroImageUrl", ""),
        "metaTitle": data.get("metaTitle", ""),
        "metaDescription": data.get("metaDescription", ""),
        "tags": data.get("tags") or [],
        "status": data.get("status", "draft"),
        "publishedAt": None,
        "scheduledPublishAt": _parse_datetime(data.get("scheduledPublishAt")),
        "createdAt": datetime.utcnow(),
        "updatedAt": datetime.utcnow(),
        "createdBy": user_id,
        "updatedBy": user_id,
    }
    if doc["status"] == "published":
        doc["publishedAt"] = datetime.utcnow()
        doc["scheduledPublishAt"] = None
    r = col.insert_one(doc)
    doc["_id"] = r.inserted_id
    return _serialize_doc(doc)


def update_article(slug: str, data: dict, user_id: int):
    col = get_collection("articles")
    updates = {"updatedAt": datetime.utcnow(), "updatedBy": user_id}
    for k in ("title", "slug", "excerpt", "content", "category", "authorId",
              "heroImageUrl", "metaTitle", "metaDescription", "tags", "status"):
        if k in data:
            updates[k] = data[k]
    if "scheduledPublishAt" in data:
        updates["scheduledPublishAt"] = _parse_datetime(data["scheduledPublishAt"])
    if updates.get("status") == "published":
        art = get_article_by_slug(slug)
        if art and not art.get("publishedAt"):
            updates["publishedAt"] = datetime.utcnow()
            updates["scheduledPublishAt"] = None
    r = col.find_one_and_update(
        {"slug": slug},
        {"$set": updates},
        return_document=True,
    )
    return _serialize_doc(r)


def delete_article(slug: str, soft=True):
    col = get_collection("articles")
    if soft:
        r = col.find_one_and_update(
            {"slug": slug},
            {"$set": {"status": "archived", "updatedAt": datetime.utcnow()}},
            return_document=True,
        )
        return r is not None
    r = col.delete_one({"slug": slug})
    return r.deleted_count > 0


def article_exists(slug: str) -> bool:
    return get_collection("articles").count_documents({"slug": slug}) > 0


def publish_scheduled_articles(now=None):
    """
    Publica artículos programados cuyo scheduledPublishAt <= now.
    Fase 4.2. Retorna número de artículos publicados.
    """
    from datetime import timezone
    col = get_collection("articles")
    cutoff = now or datetime.utcnow()
    if cutoff.tzinfo:
        cutoff = cutoff.astimezone(timezone.utc).replace(tzinfo=None)
    cursor = col.find({
        "status": "draft",
        "scheduledPublishAt": {"$lte": cutoff, "$ne": None},
    })
    count = 0
    for doc in cursor:
        r = col.find_one_and_update(
            {"_id": doc["_id"]},
            {"$set": {
                "status": "published",
                "publishedAt": datetime.utcnow(),
                "scheduledPublishAt": None,
                "updatedAt": datetime.utcnow(),
            }},
        )
        if r:
            count += 1
    return count


# --- Dashboard (Fase 2.1) ---

def get_dashboard_stats():
    """Métricas para dashboard: total, publicados, borradores, archivados."""
    col = get_collection("articles")
    total = col.count_documents({})
    published = col.count_documents({"status": "published"})
    draft = col.count_documents({"status": "draft"})
    archived = col.count_documents({"status": "archived"})
    return {"total": total, "published": published, "draft": draft, "archived": archived}


def get_recent_articles(limit=5):
    """Últimos artículos actualizados (para dashboard)."""
    return list_articles(limit=limit)


def get_articles_by_month(months=6):
    """
    Artículos creados por mes (últimos N meses) para gráfico de barras.
    Retorna [{ month: "2025-01", label: "Ene 2025", count: N }, ...] con meses vacíos en 0.
    """
    from datetime import timedelta
    col = get_collection("articles")
    now = datetime.utcnow()
    since = now - timedelta(days=months * 31)
    pipeline = [
        {"$match": {"createdAt": {"$gte": since}}},
        {"$group": {
            "_id": {"$dateToString": {"format": "%Y-%m", "date": "$createdAt"}},
            "count": {"$sum": 1},
        }},
        {"$sort": {"_id": 1}},
    ]
    rows = list(col.aggregate(pipeline))
    by_month = {r["_id"]: r["count"] for r in rows}
    month_names = {"01": "Ene", "02": "Feb", "03": "Mar", "04": "Abr", "05": "May", "06": "Jun",
                   "07": "Jul", "08": "Ago", "09": "Sep", "10": "Oct", "11": "Nov", "12": "Dic"}
    result = []
    for i in range(months):
        d = now - timedelta(days=(months - 1 - i) * 30)
        key = f"{d.year}-{d.month:02d}"
        count = by_month.get(key, 0)
        label = f"{month_names.get(f'{d.month:02d}', str(d.month))} {d.year}"
        result.append({"month": key, "label": label, "count": count})
    return result


# --- Public API (Fase 3 - Blog público) ---

def list_articles_public(limit=50, skip=0, category=None):
    """Solo artículos publicados, para blog público."""
    return list_articles(status="published", category=category, limit=limit, skip=skip)


def get_article_public(slug: str):
    """Artículo por slug, solo si está publicado."""
    doc = get_collection("articles").find_one({"slug": slug, "status": "published"})
    return _serialize_doc(doc)


# --- Article History (Fase 2.2) ---

ARTICLE_TRACKED_FIELDS = (
    "title", "slug", "excerpt", "content", "category", "authorId",
    "heroImageUrl", "metaTitle", "metaDescription", "tags", "status",
)


def _compute_changed_fields(old_doc: dict, new_data: dict) -> list:
    """Campos que cambiaron entre old_doc y new_data."""
    changed = []
    for k in ARTICLE_TRACKED_FIELDS:
        if k not in new_data:
            continue
        old_v = old_doc.get(k)
        new_v = new_data[k]
        if isinstance(old_v, list) and isinstance(new_v, list):
            if old_v != new_v:
                changed.append(k)
        elif old_v != new_v:
            changed.append(k)
    return changed


def save_article_history(article_slug: str, action: str, user_id: int, user_email: str = "",
                         old_doc: dict = None, new_data: dict = None):
    """
    Guarda entrada en articlehistory (CS-SSD: traceability).
    action: created | updated | archived | deleted
    """
    col = get_collection("articlehistory")
    entry = {
        "articleSlug": article_slug,
        "action": action,
        "userId": user_id,
        "userEmail": user_email or str(user_id),
        "createdAt": datetime.utcnow(),
        "changedFields": [],
    }
    if action == "updated" and old_doc and new_data:
        entry["changedFields"] = _compute_changed_fields(old_doc, new_data)
    elif action == "created":
        entry["changedFields"] = ["title", "slug", "status"]  # campos iniciales relevantes
    col.insert_one(entry)


def list_article_history(article_slug: str, limit=30):
    """Historial de cambios de un artículo."""
    col = get_collection("articlehistory")
    cursor = col.find({"articleSlug": article_slug}).sort("createdAt", -1).limit(limit)
    return [_serialize_doc(d) for d in cursor]


def article_to_markdown(art: dict) -> str:
    """Convierte artículo a Markdown con frontmatter. Fase 4.4."""
    import json
    fm = {
        "title": art.get("title", ""),
        "slug": art.get("slug", ""),
        "excerpt": art.get("excerpt", ""),
        "category": art.get("category", ""),
        "metaTitle": art.get("metaTitle", ""),
        "metaDescription": art.get("metaDescription", ""),
        "tags": art.get("tags") or [],
        "status": art.get("status", "draft"),
    }
    lines = ["---", json.dumps(fm, ensure_ascii=False, indent=2), "---", ""]
    if art.get("excerpt"):
        lines.append(art["excerpt"] + "\n")
    lines.append(art.get("content") or "")
    return "\n".join(lines)


# --- Public API (Fase 3) ---

def get_article_public(slug: str):
    """Artículo por slug solo si está publicado. Para blog público."""
    doc = get_collection("articles").find_one({"slug": slug, "status": "published"})
    return _serialize_doc(doc)
