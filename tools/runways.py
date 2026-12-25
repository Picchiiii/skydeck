"""Makes ``skydeck/data/runways.csv`` from the public list of OurAirports.

Usage: ``python tools/runways.py runways.csv`` with the file from
https://davidmegginson.github.io/ourairports-data/runways.csv.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "skydeck/data"
COLUMNS = ("icao", "a", "b", "length_ft", "width_ft", "surface", "heading_a", "short_a", "short_b")
MIN_LENGTH_FT = 1_000
HARD = re.compile(r"ASP|CON|BIT|PAV|PEM|TAR|MAC|PSP|COP|^[CBX]$", re.IGNORECASE)


def ident(text: str) -> str | None:
    """Return a runway name with two digits, or None for water and helipads."""
    match = re.fullmatch(r"(\d{1,2})([LCR]?)", text.strip().upper())
    return f"{int(match[1]):02d}{match[2]}" if match and 1 <= int(match[1]) <= 36 else None


def main() -> None:
    """Read the list, keep what SkyDeck needs and write it."""
    with (DATA / "airports.csv").open(encoding="utf-8") as file:
        known = {row["icao"] for row in csv.DictReader(file)}
    rows = []
    with Path(sys.argv[1]).open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            a, b = ident(row["le_ident"]), ident(row["he_ident"])
            length = int(row["length_ft"] or 0)
            closed = row["closed"] == "1"
            if row["airport_ident"] not in known or closed or not a or length < MIN_LENGTH_FT:
                continue
            surface = "H" if HARD.search(row["surface"].split("-")[0]) else "S"
            if not row["surface"]:
                surface = ""
            heading = row["le_heading_degT"]
            rows.append(
                (
                    row["airport_ident"], a, b or "", length, row["width_ft"], surface,
                    round(float(heading)) % 360 if heading else "",
                    row["le_displaced_threshold_ft"], row["he_displaced_threshold_ft"],
                )
            )  # fmt: skip
    with (DATA / "runways.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(sorted(rows))
    print(f"{len(rows)} runways at {len({r[0] for r in rows})} airports")


if __name__ == "__main__":
    main()
