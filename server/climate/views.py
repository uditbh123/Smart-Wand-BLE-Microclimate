import json
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods

from .ingest import InvalidReading, parse_payload
from .models import Reading
from .monitor import current_status
from .vpd import VPD_HIGH, VPD_LOW

MAX_HOURS = 24 * 7
MAX_POINTS = 300  # per zone; more than this is not visible on the chart


@require_GET
def dashboard(request):
    return render(request, "climate/dashboard.html", {"vpd_low": VPD_LOW, "vpd_high": VPD_HIGH})


@require_GET
def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


@require_GET
def status(request):
    return JsonResponse(current_status())


@csrf_exempt  # sensors use a token, not a browser session
@require_http_methods(["GET", "POST"])
def readings(request):
    return _store(request) if request.method == "POST" else _history(request)


def _store(request):
    expected = f"Bearer {settings.DEVICE_TOKEN}"
    if not constant_time_compare(request.headers.get("Authorization", ""), expected):
        return JsonResponse({"error": "missing or wrong device token"}, status=401)
    try:
        new = parse_payload(json.loads(request.body))
    except InvalidReading as error:
        return JsonResponse({"error": str(error)}, status=400)
    except ValueError:
        return JsonResponse({"error": "body is not valid JSON"}, status=400)
    Reading.objects.bulk_create(new, ignore_conflicts=True)
    return JsonResponse({"accepted": len(new)}, status=201)


def _history(request):
    try:
        hours = int(request.GET.get("hours", 24))
    except ValueError:
        hours = 0
    if not 1 <= hours <= MAX_HOURS:
        return JsonResponse({"error": f"hours must be between 1 and {MAX_HOURS}"}, status=400)

    since = timezone.now() - timedelta(hours=hours)
    series = {}
    for zone in Reading.Zone.values:
        rows = list(
            Reading.objects.filter(zone=zone, recorded_at__gte=since)
            .order_by("recorded_at").values_list("recorded_at", "vpd")
        )
        step = max(1, -(-len(rows) // MAX_POINTS))
        # Count back from the newest reading so it is always included
        series[zone] = [
            {"time": time.isoformat(), "vpd": round(vpd, 2)} for time, vpd in rows[::-1][::step][::-1]
        ]
    return JsonResponse({"hours": hours, "series": series})
