"""Builds the website and puts it on Vercel, with or without the download.

Usage::

    python website/publish.py          # publish, download as before
    python website/publish.py on       # publish with the downloads for Windows and Android
    python website/publish.py off      # publish without it; the file is gone as well
    python website/publish.py --build  # only build into website/build

With the download on, it also writes ``update.json``, which SkyDeck and its Android app read
to offer a new version. See docs/adr/0016-updates.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import qrcode
import qrcode.image.svg

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = HERE / "build"
CONFIG = HERE / "site.toml"
EXE = ROOT / "dist" / "SkyDeck.exe"
APK = ROOT / "android/app/build/outputs/apk/release/app-release.apk"
CHANGELOG = ROOT / "CHANGELOG.md"
FILES = ("site.css", "site.js", "vercel.json", "img", "fonts")


def fill(page: str, download: bool, values: dict[str, str]) -> str:
    """Return the page with one of the two download variants and all values."""
    drop, keep = ("off", "on") if download else ("on", "off")
    page = re.sub(rf"[ \t]*<!--download:{drop}-->.*?<!--/download-->\n", "", page, flags=re.S)
    page = re.sub(rf"[ \t]*<!--(download:{keep}|/download)-->\n", "", page)
    for name, value in values.items():
        page = page.replace(f"{{{{{name}}}}}", value)
    if left := re.findall(r"\{\{\w+\}\}|<!--/?download", page):
        raise ValueError(f"Not filled in: {left}")
    return page


def apk_details() -> dict[str, object] | None:
    """Return what Gradle wrote about the built Android app, or None without one."""
    details = APK.with_name("output-metadata.json")
    if not (APK.is_file() and details.is_file()):
        return None
    return json.loads(details.read_text(encoding="utf-8"))["elements"][0]


def apk_version() -> str | None:
    """Return the version of the built Android app, or None without one."""
    details = apk_details()
    return None if details is None else str(details["versionName"])


def release_notes(changelog: str, version: str) -> str:
    """Return the changelog entry of a version as plain text, for the update dialog."""
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.M | re.S
    )
    if not match:
        return ""
    lines: list[str] = []
    for line in match[1].splitlines():
        text = line.strip()
        if not text:
            continue
        if line.startswith("  ") and lines:  # A bullet that goes on in the next line.
            lines[-1] += f" {text}"
        elif text.startswith("### "):
            lines.append(f"{text[4:]}:")
        else:
            lines.append(text)
    text = "\n".join(lines)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)  # Links keep their words.
    return text.replace("**", "").replace("`", "")


def file_facts(path: Path) -> dict[str, object]:
    """Return size and SHA-256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return {"size": path.stat().st_size, "sha256": digest.hexdigest()}


def update_info(version: str, url: str, notes: str) -> dict[str, object]:
    """Return the content of ``update.json``: the newest version of both downloads."""
    details = apk_details() or {}
    return {
        "version": version,
        "notes": notes,
        "windows": {"url": f"{url}/SkyDeck.exe", **file_facts(EXE)},
        "android": {
            "versionName": details.get("versionName"),
            "versionCode": details.get("versionCode"),
            "url": f"{url}/SkyDeck.apk",
            **file_facts(APK),
        },
    }


def build(config: dict[str, object]) -> None:
    """Write the finished website to ``website/build``."""
    download = bool(config["download"])
    version = re.search(r'__version__ = "(.+)"', (ROOT / "skydeck/__init__.py").read_text())[1]
    if download and not EXE.is_file():
        sys.exit(f"{EXE} does not exist. Build it first, see docs/DEVELOPMENT.md.")
    if download and apk_version() != version:
        sys.exit(f"The Android app is missing or not {version}. See docs/DEVELOPMENT.md.")
    BUILD.mkdir(exist_ok=True)
    for old in BUILD.iterdir():
        if old.name != ".vercel":  # Remembers the project.
            shutil.rmtree(old) if old.is_dir() else old.unlink()
    for name in FILES:
        source = HERE / name
        copy = shutil.copytree if source.is_dir() else shutil.copy2
        copy(source, BUILD / name)
    values = {
        "version": version,
        "maker": str(config["maker"]),
        "url": str(config["url"]),
        "size": str(round(EXE.stat().st_size / 1_000_000)) if download else "",
    }
    page = fill((HERE / "index.html").read_text(encoding="utf-8"), download, values)
    (BUILD / "index.html").write_text(page, encoding="utf-8", newline="\n")
    if download:
        shutil.copy2(EXE, BUILD / "SkyDeck.exe")
        shutil.copy2(APK, BUILD / "SkyDeck.apk")
        code = qrcode.make(
            f"{config['url']}/#app", image_factory=qrcode.image.svg.SvgPathImage, border=2
        )
        code.save(BUILD / "img/app-code.svg")
        notes = release_notes(CHANGELOG.read_text(encoding="utf-8"), version)
        info = update_info(version, str(config["url"]), notes)
        text = json.dumps(info, indent=2, ensure_ascii=False) + "\n"
        (BUILD / "update.json").write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("download", nargs="?", choices=["on", "off"], help="show the download")
    parser.add_argument("--build", action="store_true", help="only build, do not publish")
    args = parser.parse_args()
    text = CONFIG.read_text(encoding="utf-8")
    if args.download:
        state = "true" if args.download == "on" else "false"
        text = re.sub(r"(?m)^download = \w+", f"download = {state}", text)
    config = tomllib.loads(text)
    build(config)
    if args.build:
        print(f"Built in {BUILD}")
        return 0
    vercel = shutil.which("vercel")
    if vercel is None:
        sys.exit("The Vercel command line is missing. Install it with: npm install -g vercel")
    if not (BUILD / ".vercel").is_dir():
        link = [vercel, "link", "--yes", "--project", str(config["project"])]
        subprocess.run(link, cwd=BUILD, check=True)
    subprocess.run([vercel, "deploy", "--prod", "--yes"], cwd=BUILD, check=True)
    CONFIG.write_text(text, encoding="utf-8", newline="\n")  # Only what is really online.
    print(f"\nOnline: {config['url']}\nDownload: {'on' if config['download'] else 'off'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
