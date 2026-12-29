"""Sends realistic made-up readings to the API, for use without the hardware.

    python tools/simulator.py --history 24     load the past 24 hours
    python tools/simulator.py --live           send new readings every 10 seconds
"""
import argparse
import json
import math
import os
import random
import time
import urllib.request
from datetime import datetime, timedelta, timezone

# Zone: (average °C, daily swing in °C, average humidity %)
ZONES = {"canopy": (24, 4, 62), "fruit": (22.5, 3, 72), "root": (21, 2, 84)}


def readings_at(moment):
    # Warmest at 12:00 UTC, about 14:00 or 15:00 in Finland
    warmth = math.cos((moment.hour + moment.minute / 60 - 12) / 24 * 2 * math.pi)
    return [
        {
            "zone": zone,
            "temperature": round(average + swing * warmth + random.gauss(0, 0.2), 1),
            "humidity": round(min(99, humidity - 12 * warmth + random.gauss(0, 1)), 1),
            "recorded_at": moment.isoformat(),
        }
        for zone, (average, swing, humidity) in ZONES.items()
    ]


def send(url, token, readings):
    request = urllib.request.Request(
        f"{url}/api/readings",
        data=json.dumps({"device": "simulator", "readings": readings}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)["accepted"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--history", type=int, metavar="HOURS", default=0)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    token = os.getenv("DEVICE_TOKEN", "local-device-token")

    now = datetime.now(timezone.utc)
    past = [r for m in range(args.history * 60, -1, -5) for r in readings_at(now - timedelta(minutes=m))]
    for start in range(0, len(past), 300):
        send(args.url, token, past[start:start + 300])
    print(f"Sent {len(past)} readings")

    while args.live:
        time.sleep(10)
        send(args.url, token, readings_at(datetime.now(timezone.utc)))


if __name__ == "__main__":
    main()
