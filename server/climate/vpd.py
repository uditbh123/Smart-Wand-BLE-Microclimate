"""Climate rules. The formula and limits match the Smart Wand firmware."""
import math

VPD_LOW = 0.4   # kPa; below this the air is too humid and mould can grow
VPD_HIGH = 1.6  # kPa; above this the air is too dry and plants wilt
MAX_ZONE_DIFFERENCE = 5.0  # °C between canopy and root


def calculate_vpd(temperature: float, humidity: float) -> float:
    """Vapour pressure deficit in kPa (Magnus formula)."""
    saturation = 0.6108 * math.exp(17.27 * temperature / (temperature + 237.3))
    return saturation * (1 - humidity / 100)


def classify(vpd: float) -> str:
    if vpd < VPD_LOW:
        return "too_humid"
    if vpd > VPD_HIGH:
        return "too_dry"
    return "ok"
