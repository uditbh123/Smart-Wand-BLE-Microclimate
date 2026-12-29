"""Checks sensor data before it is stored."""
import math
from datetime import timedelta

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Reading
from .vpd import calculate_vpd

# What a DHT22 sensor can physically report
LIMITS = {"temperature": (-40, 80), "humidity": (0, 100)}
MAX_READINGS = 500


class InvalidReading(ValueError):
    pass


def _number(item, name):
    value = item.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InvalidReading(f"{name} must be a number")
    low, high = LIMITS[name]
    if not low <= value <= high:
        raise InvalidReading(f"{name} must be between {low} and {high}")
    return float(value)


def _time(item, now):
    raw = item.get("recorded_at")
    if raw is None:
        return now
    try:
        value = parse_datetime(raw)
    except (TypeError, ValueError):
        value = None
    if value is None or timezone.is_naive(value):
        raise InvalidReading("recorded_at must be an ISO 8601 time with a time zone")
    if value > now + timedelta(minutes=5):
        raise InvalidReading("recorded_at is in the future")
    return value


def parse_payload(payload) -> list[Reading]:
    """Turns a request body into unsaved readings, or raises InvalidReading."""
    if not isinstance(payload, dict):
        raise InvalidReading("body must be a JSON object")
    device, items = payload.get("device"), payload.get("readings")
    if not isinstance(device, str) or not 1 <= len(device) <= 50:
        raise InvalidReading("device must be 1 to 50 characters")
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_READINGS:
        raise InvalidReading(f"readings must be a list of 1 to {MAX_READINGS} items")

    now = timezone.now()
    result = []
    for position, item in enumerate(items):
        try:
            if not isinstance(item, dict):
                raise InvalidReading("must be an object")
            if item.get("zone") not in Reading.Zone.values:
                raise InvalidReading(f"zone must be one of {', '.join(Reading.Zone.values)}")
            temperature, humidity = _number(item, "temperature"), _number(item, "humidity")
            result.append(Reading(
                device=device, zone=item["zone"], temperature=temperature, humidity=humidity,
                vpd=calculate_vpd(temperature, humidity), recorded_at=_time(item, now),
            ))
        except InvalidReading as error:
            raise InvalidReading(f"readings[{position}]: {error}") from None
    return result
