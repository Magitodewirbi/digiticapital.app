"""URLs de content (articles, authors, categories)."""
from django.urls import path
from content.views import (
    article_list_create,
    article_detail,
    article_export,
    article_history,
    author_list_create,
    author_detail,
    category_list,
    dashboard_view,
    newsletter_send,
    public_article_list,
    public_article_detail,
    upload_image,
)

urlpatterns = [
    path("dashboard/", dashboard_view),
    path("upload/", upload_image),
    path("newsletter/send/", newsletter_send),
    path("public/articles/", public_article_list),
    path("public/articles/<str:slug>/", public_article_detail),
    path("articles/", article_list_create),
    path("articles/<str:slug>/history/", article_history),
    path("articles/<str:slug>/export/", article_export),
    path("articles/<str:slug>/", article_detail),
    path("authors/", author_list_create),
    path("authors/<str:author_id>/", author_detail),
    path("categories/", category_list),
]
