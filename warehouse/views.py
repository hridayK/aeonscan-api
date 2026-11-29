from django.http import JsonResponse


def health(request):
    """Return 200 for readiness checks. No authentication is required."""
    return JsonResponse({"status": "ok"})
