"""Works out the current state of the greenhouse from stored readings."""
from datetime import timedelta

from django.utils import timezone

from .models import Reading
from .vpd import MAX_ZONE_DIFFERENCE, classify

# A silent sensor must never look healthy
STALE_AFTER = timedelta(minutes=10)

MESSAGES = {
    "ok": "Healthy",
    "too_humid": "Too humid: risk of mould",
    "too_dry": "Too dry: risk of wilting",
    "no_data": "No recent data: check the sensor",
}


def current_status() -> dict:
    now = timezone.now()
    zones, fresh = [], {}
    for zone in Reading.Zone:
        latest = Reading.objects.filter(zone=zone).order_by("-recorded_at").first()
        state = "no_data"
        if latest and now - latest.recorded_at <= STALE_AFTER:
            state = classify(latest.vpd)
            fresh[zone] = latest
        zones.append({
            "zone": zone.value,
            "label": zone.label,
            "state": state,
            "message": MESSAGES[state],
            "temperature": latest and round(latest.temperature, 1),
            "humidity": latest and round(latest.humidity),
            "vpd": latest and round(latest.vpd, 2),
            "recorded_at": latest and latest.recorded_at.isoformat(),
            "device": latest and latest.device,
        })

    warnings = [f"{z['label']}: {z['message']}" for z in zones if z["state"] != "ok"]
    canopy, root = fresh.get(Reading.Zone.CANOPY), fresh.get(Reading.Zone.ROOT)
    if canopy and root and abs(canopy.temperature - root.temperature) > MAX_ZONE_DIFFERENCE:
        warnings.append("Large temperature difference between canopy and root: check air circulation")
    return {"zones": zones, "warnings": warnings}
