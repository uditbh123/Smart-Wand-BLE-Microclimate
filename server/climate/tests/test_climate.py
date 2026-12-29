import json
from datetime import timedelta

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from climate.models import Reading
from climate.vpd import calculate_vpd, classify


class VpdTests(SimpleTestCase):
    def test_known_value(self):
        # Saturation pressure at 25 °C is about 3.17 kPa, so half of it at 50% humidity
        self.assertAlmostEqual(calculate_vpd(25, 50), 1.58, places=2)

    def test_fully_humid_air_has_no_deficit(self):
        self.assertEqual(calculate_vpd(20, 100), 0)

    def test_limits_themselves_are_healthy(self):
        for vpd, expected in [(0.39, "too_humid"), (0.4, "ok"), (1.6, "ok"), (1.61, "too_dry")]:
            with self.subTest(vpd=vpd):
                self.assertEqual(classify(vpd), expected)


@override_settings(DEVICE_TOKEN="test-token")
class IngestTests(TestCase):
    def send(self, body, token="test-token"):
        data = body if isinstance(body, str) else json.dumps(body)
        return self.client.post("/api/readings", data, content_type="application/json",
                                headers={"Authorization": f"Bearer {token}"})

    def send_one(self, **changes):
        reading = {"zone": "root", "temperature": 21, "humidity": 60, **changes}
        return self.send({"device": "wand-1", "readings": [reading]})

    def test_valid_reading_is_stored_with_vpd(self):
        self.assertEqual(self.send_one().status_code, 201)
        self.assertAlmostEqual(Reading.objects.get().vpd, calculate_vpd(21, 60))

    def test_wrong_token_is_refused(self):
        self.assertEqual(self.send({}, token="wrong").status_code, 401)
        self.assertEqual(self.client.post("/api/readings").status_code, 401)

    def test_bad_values_are_refused(self):
        future = (timezone.now() + timedelta(hours=1)).isoformat()
        cases = [
            {"zone": "roof"}, {"zone": ["root"]}, {"temperature": 81}, {"temperature": "21"}, {"temperature": True},
            {"temperature": float("nan")}, {"humidity": 101}, {"humidity": None},
            {"recorded_at": "yesterday"}, {"recorded_at": 5}, {"recorded_at": "2026-02-31T10:00:00Z"},
            {"recorded_at": "2026-12-01T10:00:00"}, {"recorded_at": future},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(self.send_one(**case).status_code, 400)
        self.assertFalse(Reading.objects.exists())

    def test_bad_bodies_are_refused(self):
        for body in ["not json", [], {}, {"device": "a", "readings": []}, {"device": "a", "readings": [1]}]:
            with self.subTest(body=body):
                self.assertEqual(self.send(body).status_code, 400)

    def test_one_bad_reading_rejects_the_whole_batch(self):
        good = {"zone": "root", "temperature": 21, "humidity": 60}
        response = self.send({"device": "wand-1", "readings": [good, {**good, "humidity": 200}]})
        self.assertIn("readings[1]", response.json()["error"])
        self.assertFalse(Reading.objects.exists())

    def test_resending_does_not_create_duplicates(self):
        moment = timezone.now().isoformat()
        for _ in range(2):
            self.assertEqual(self.send_one(recorded_at=moment).status_code, 201)
        self.assertEqual(Reading.objects.count(), 1)


class MonitorTests(TestCase):
    def add(self, zone, temperature=21, humidity=60, minutes_ago=0):
        Reading.objects.create(device="wand-1", zone=zone, temperature=temperature, humidity=humidity,
                               vpd=calculate_vpd(temperature, humidity),
                               recorded_at=timezone.now() - timedelta(minutes=minutes_ago))

    def state(self):
        data = self.client.get("/api/status").json()
        return {z["zone"]: z["state"] for z in data["zones"]}, data["warnings"]

    def test_healthy_greenhouse_has_no_warnings(self):
        for zone in Reading.Zone.values:
            self.add(zone)
        states, warnings = self.state()
        self.assertEqual(set(states.values()), {"ok"})
        self.assertEqual(warnings, [])

    def test_unsafe_zones_are_reported(self):
        self.add("canopy", 24, 30)
        self.add("fruit")
        self.add("root", 21, 95)
        states, warnings = self.state()
        self.assertEqual(states, {"canopy": "too_dry", "fruit": "ok", "root": "too_humid"})
        self.assertEqual(len(warnings), 2)

    def test_silent_sensor_is_not_shown_as_healthy(self):
        self.add("canopy", minutes_ago=11)
        self.assertEqual(self.state()[0]["canopy"], "no_data")

    def test_newest_reading_decides_the_state(self):
        self.add("root", humidity=95, minutes_ago=5)
        self.add("root")
        self.assertEqual(self.state()[0]["root"], "ok")

    def test_large_temperature_difference_is_reported(self):
        self.add("canopy", 27)
        self.add("fruit")
        self.add("root", 21)
        self.assertIn("air circulation", " ".join(self.state()[1]))

    def test_history_respects_the_period_and_keeps_the_newest_point(self):
        for minutes in range(0, 60 * 26, 4):
            self.add("root", humidity=50 if minutes == 0 else 60, minutes_ago=minutes)
        points = self.client.get("/api/readings?hours=24").json()["series"]["root"]
        self.assertLessEqual(len(points), 300)
        self.assertEqual(points[-1]["vpd"], round(calculate_vpd(21, 50), 2))
        self.assertEqual(points, sorted(points, key=lambda p: p["time"]))

    def test_invalid_period_is_refused(self):
        for hours in ["0", "-1", "999", "abc"]:
            with self.subTest(hours=hours):
                self.assertEqual(self.client.get(f"/api/readings?hours={hours}").status_code, 400)

    def test_pages_load(self):
        for url in ["/", "/health"]:
            self.assertEqual(self.client.get(url).status_code, 200)
