"""User settings, stored in the database and edited from the web page."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from skydeck.units import Units


class VSpeeds(BaseModel):
    """Takeoff speeds for one aircraft, in knots IAS."""

    model_config = ConfigDict(extra="forbid")

    v1: int | None = Field(None, ge=20, le=250)
    vr: int | None = Field(None, ge=20, le=250)


AirlineCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
AirlineName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class Settings(BaseModel):
    """All settings with their defaults."""

    model_config = ConfigDict(extra="forbid")

    units: Units = Units()
    voice_language: Literal["en-US", "en-GB"] = "en-US"  # accent the co-pilot listens for
    away: bool = False  # own Tailscale devices may watch; can be changed on the PC only
    voice_name_first: bool = False  # react only after "co-pilot"
    alerts: dict[str, bool] = {}  # alert id to on/off; missing ids are on
    reserve_kg: float | None = Field(None, ge=0, le=200_000)
    bank_limit_deg: float = Field(35, ge=10, le=90)
    v_speeds: dict[str, VSpeeds] = {}  # by aircraft title
    g_limit: float = Field(7, ge=1.5, le=12)
    bingo_kg: dict[str, Annotated[float, Field(ge=0, le=200_000)]] = {}  # by title; 0 is off
    cabin: Literal["off", "airline", "all"] = "airline"  # flights with cabin announcements
    checklists: dict[str, str] = {}  # aircraft title to checklist id; "" is automatic
    simbrief_user: str = Field("", max_length=64, pattern=r"^[\w .@-]*$")  # name or pilot ID
    simbrief_auto: bool = True  # import new plans while parked
    auto_update: bool = True  # look for a new SkyDeck.exe at each start
    virtual_airlines: dict[AirlineCode, AirlineName] = Field(  # airline code to name
        {"IGO": "IndiGo Virtual", "AIC": "Air India Virtual"}, max_length=20
    )

    def merged(self, changes: Settings) -> Settings:
        """Return a copy with only the fields set in ``changes`` replaced.

        Units and entries of dictionaries are merged one by one, so two
        devices can change different ones without undoing each other.
        """
        update = {name: getattr(changes, name) for name in changes.model_fields_set}
        for name in ("alerts", "v_speeds", "bingo_kg", "checklists"):
            if name in update:
                update[name] = {**getattr(self, name), **update[name]}
        if "units" in update:
            chosen = changes.units.model_dump(exclude_unset=True)
            update["units"] = self.units.model_copy(update=chosen)
        return self.model_copy(update=update)
