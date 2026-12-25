"""Builds the website and puts it on Vercel, with or without the download.

Usage::

    python website/publish.py          # publish, download as before
    python website/publish.py on       # publish with the downloads for Windows and Android
    python website/publish.py off      # publish without it; the file is gone as well
    python website/publish.py --build  # only build into website/build
"""

from __future__ import annotations

import argparse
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


def apk_version() -> str | None:
    """Return the version of the built Android app, or None without one."""
    details = APK.with_name("output-metadata.json")
    if not (APK.is_file() and details.is_file()):
        return None
    return json.loads(details.read_text(encoding="utf-8"))["elements"][0]["versionName"]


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
