from django.http import HttpRequest, JsonResponse


def health(request:HttpRequest)->JsonResponse:
    """Return 200 for readiness checks. No authentication is required."""
    return JsonResponse({"status": "ok"})
