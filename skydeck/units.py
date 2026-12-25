"""Units for display and speech.

Everything inside SkyDeck, the API and the logbook stays in the units of the field
names, such as ``fuel_kg``. Only text for people is converted. Altitudes stay in
feet and speeds in knots, because that is what aircraft instruments show.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

LB_PER_KG = 2.2046226
INHG_PER_HPA = 0.0295300
KM_PER_NM = 1.852


class Units(BaseModel):
    """The chosen units."""

    model_config = ConfigDict(extra="forbid")

    weight: Literal["kg", "lb"] = "kg"
    distance: Literal["nm", "km"] = "nm"
    temperature: Literal["c", "f"] = "c"
    pressure: Literal["hpa", "inhg"] = "hpa"

    def weight_text(self, kg: float) -> str:
        """Return a weight such as ``6,200 kg``."""
        return f"{kg * LB_PER_KG:,.0f} lb" if self.weight == "lb" else f"{kg:,.0f} kg"

    def distance_text(self, nm: float) -> str:
        """Return a distance such as ``42 NM``."""
        value, name = (nm * KM_PER_NM, "km") if self.distance == "km" else (nm, "NM")
        return f"{value:.1f} {name}" if value < 10 else f"{value:,.0f} {name}"

    def temperature_text(self, celsius: float) -> str:
        """Return a temperature such as ``15 °C``."""
        if self.temperature == "f":
            return f"{round(celsius * 9 / 5 + 32)} °F"
        return f"{celsius:g} °C"

    def pressure_text(self, hpa: float) -> str:
        """Return an altimeter setting in both units, the chosen one first."""
        metric, inches = f"{round(hpa)} hPa", f"{hpa * INHG_PER_HPA:.2f} inHg"
        return f"{inches} ({metric})" if self.pressure == "inhg" else f"{metric} ({inches})"

    def pressure_speech(self, hpa: float) -> str:
        """Return an altimeter setting as pilots read it, digit by digit."""
        if self.pressure == "inhg":
            return f"Altimeter {' '.join(str(round(hpa * INHG_PER_HPA * 100)))}"
        return f"Q N H {' '.join(str(round(hpa)))}"
