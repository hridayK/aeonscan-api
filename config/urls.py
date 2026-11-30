import os

from django.conf import settings
from django.contrib import admin
from django.http import HttpRequest, HttpResponse
from django.urls import include, path, re_path

from warehouse.views import health


def serve_spa(request: HttpRequest) -> HttpResponse:
    """Serve the React index.html for client-side routes (SPA fallback)."""
    if not settings.SPA_DIST_DIR:
        return HttpResponse("Not found.", status=404)
    index_path: str = os.path.join(settings.SPA_DIST_DIR, "index.html")
    try:
        with open(index_path, "r", encoding="utf-8") as handle:
            content: str = handle.read()
    except OSError:
        return HttpResponse("Not found.", status=404)
    return HttpResponse(content, content_type="text/html")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("api/", include("warehouse.urls")),
    # SPA fallback: any unmatched route serves index.html so client-side
    # routes such as /login, /dashboard and /users work on a hard refresh.
    re_path(r"^.*$", serve_spa),
]
