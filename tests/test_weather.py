"""Decoding of METAR and TAF."""

import pytest

from skydeck.flight.weather import decode_metar, decode_phenomenon, decode_taf, spoken_weather

METAR = {
    "icaoId": "VABB", "obsTime": 1000, "temp": 24, "dewp": 19, "wdir": 290, "wspd": 14,
    "wgst": 26, "visib": 0.5, "altim": 1013, "wxString": "+TSRA BR", "rawOb": "METAR VABB",
    "clouds": [{"cover": "SCT", "base": 1200, "type": "CB"}, {"cover": "OVC", "base": 400}],
}  # fmt: skip


@pytest.mark.parametrize(
    ("code", "text"),
    [
        ("-SHRA", "light rain showers"),
        ("+TSRA", "thunderstorm with heavy rain"),
        ("TS", "thunderstorm"),
        ("VCSH", "showers nearby"),
        ("VCTS", "thunderstorm nearby"),
        ("MIFG", "shallow fog"),
        ("FZRA", "freezing rain"),
        ("RASN", "rain and snow"),
        ("HZ", "haze"),
        ("NSW", "no significant weather"),
        ("//", "//"),
    ],
)
def test_phenomena(code, text):
    assert decode_phenomenon(code) == text


def test_metar():
    result = decode_metar(METAR, "27")
    assert result["text"] == (
        "Wind 290° 14 kt, gusts 26 kt. Visibility 800 m. Thunderstorm with heavy rain, mist. "
        "Scattered clouds at 1,200 ft (thunderclouds), overcast at 400 ft."
    )
    assert result["qnh"] == "1013 hPa (29.91 inHg)"
    assert result["runway_wind"] == {"runway": "27", "headwind_kt": 13, "crosswind_kt": 5}
    assert result["cautions"] == ["Low visibility", "Thunderstorm", "Strong gusts", "Low clouds"]
    assert "Tailwind on runway 09" in decode_metar(METAR, "09")["cautions"]


def test_metar_with_little_information():
    result = decode_metar({"icaoId": "ZZZZ", "clouds": [], "visib": "", "wspd": 0, "wdir": 0})
    assert (result["text"], result["cautions"]) == ("Calm wind.", [])
    assert result["qnh"] is None and result["temperature"] is None
    assert decode_metar({"icaoId": "KSFO", "visib": 3})["text"] == "Visibility 3 miles."
    assert decode_metar({"icaoId": "EGLL", "visib": "6+"})["text"] == "Good visibility."


def test_spoken_weather():
    assert spoken_weather(METAR, "Mumbai") == (
        "Arrival weather for Mumbai. Wind 2 9 0 at 14 knots, gusting 26. Visibility 800 meters. "
        "thunderstorm with heavy rain. mist. Q N H 1 0 1 3."
    )


def period(start, end, change=None, chance=None, **values):
    return {"timeFrom": start, "timeTo": end, "fcstChange": change, "probability": chance, **values}


def test_taf():
    taf = {
        "icaoId": "EGLL",
        "fcsts": [
            period(0, 10, wdir=250, wspd=20, wgst=35, visib="6+", wxString="RA", clouds=[]),
            period(5, 10, "TEMPO", 30, visib=0.5, clouds=[]),
            period(10, 20, "BECMG", wdir=180, wspd=5, clouds=[]),
            period(20, 30, "FM", wdir=90, wspd=8, visib="6+", clouds=[]),
        ],
    }
    periods = decode_taf(taf, arrival=7)["periods"]
    assert [p["at_arrival"] for p in periods] == [True, True, False, False]
    assert (periods[1]["label"], periods[1]["text"]) == ("30% chance", "Visibility 800 m.")
    assert periods[1]["cautions"] == ["Low visibility"]
    # A changed wind ends the gusts, but the rain goes on until "FM" starts afresh.
    assert periods[2]["text"] == "Wind 180° 5 kt. Good visibility. Rain."
    assert periods[3]["text"] == "Wind 090° 8 kt. Good visibility."
