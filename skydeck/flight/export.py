"""Writes recorded flights as KML for Google Earth and GPX for other map programs."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any
from xml.sax.saxutils import escape

from skydeck.flight.recording import Columns

FT_TO_M = 0.3048


def flight_name(flight: dict[str, Any]) -> str:
    """Return a title such as "IGO2045 VIDP to VABB"."""
    route = f"{flight['departure'] or 'Unknown'} to {flight['arrival'] or 'unknown'}"
    return f"{flight['callsign']} {route}" if flight["callsign"] else route


def _points(flight: dict[str, Any], columns: Columns) -> Iterator[tuple[float, float, float, str]]:
    """Yield latitude, longitude, altitude in metres and UTC time."""
    start = datetime.fromisoformat(flight["started_at"])
    rows = zip(columns["t"], columns["lat"], columns["lon"], columns["alt_msl_ft"], strict=True)
    for t, lat, lon, altitude in rows:
        time = (start + timedelta(seconds=t)).isoformat(timespec="milliseconds")
        yield lat, lon, round((altitude or 0) * FT_TO_M, 1), time.replace("+00:00", "Z")


def to_kml(flight: dict[str, Any], columns: Columns) -> str:
    """Return the flight as a line down to the ground and an aircraft that moves with time."""
    points = list(_points(flight, columns))
    name = escape(flight_name(flight))
    line = " ".join(f"{lon},{lat},{m}" for lat, lon, m, _ in points)
    times = "".join(f"<when>{time}</when>" for *_, time in points)
    places = "".join(f"<gx:coord>{lon} {lat} {m}</gx:coord>" for lat, lon, m, _ in points)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:gx="http://www.google.com/kml/ext/2.2">
<Document>
<name>{name}</name>
<description>{escape(flight["aircraft"] or "")}</description>
<Style id="path">
<LineStyle><color>ff38b9ff</color><width>3</width></LineStyle>
<PolyStyle><color>4038b9ff</color></PolyStyle>
</Style>
<Placemark><name>Path</name><styleUrl>#path</styleUrl>
<LineString><extrude>1</extrude><altitudeMode>absolute</altitudeMode>
<coordinates>{line}</coordinates></LineString></Placemark>
<Placemark><name>{name}</name>
<gx:Track><altitudeMode>absolute</altitudeMode>{times}{places}</gx:Track></Placemark>
</Document>
</kml>
"""


def to_gpx(flight: dict[str, Any], columns: Columns) -> str:
    """Return the flight as a GPX 1.1 track."""
    points = "\n".join(
        f'<trkpt lat="{lat}" lon="{lon}"><ele>{m}</ele><time>{time}</time></trkpt>'
        for lat, lon, m, time in _points(flight, columns)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="SkyDeck" xmlns="http://www.topografix.com/GPX/1/1">
<trk><name>{escape(flight_name(flight))}</name><trkseg>
{points}
</trkseg></trk>
</gpx>
"""
