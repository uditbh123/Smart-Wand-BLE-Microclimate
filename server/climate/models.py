from django.db import models
from django.utils import timezone


class Reading(models.Model):
    class Zone(models.TextChoices):
        CANOPY = "canopy", "Canopy"
        FRUIT = "fruit", "Fruit"
        ROOT = "root", "Root"

    device = models.CharField(max_length=50)
    zone = models.CharField(max_length=10, choices=Zone.choices)
    temperature = models.FloatField(help_text="°C")
    humidity = models.FloatField(help_text="% relative humidity")
    vpd = models.FloatField(help_text="kPa, calculated when the reading arrives")
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["zone", "-recorded_at"])]
        constraints = [
            # A sensor that resends after a lost reply must not create duplicates
            models.UniqueConstraint(fields=["device", "zone", "recorded_at"], name="one_reading_per_moment")
        ]
