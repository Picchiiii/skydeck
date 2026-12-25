"""Keeps the reference documentation in step with the code."""

import re
from dataclasses import fields
from pathlib import Path

import pytest

from skydeck import __version__
from skydeck.__main__ import parse_args
from skydeck.app import WEB_DIR, create_app
from skydeck.doctor import firewall_command
from skydeck.settings import Settings
from skydeck.sim.mock import MockSource
from skydeck.sim.simvars import load_events, load_profiles, load_simvars
from skydeck.sim.telemetry import Telemetry

ROOT = Path(__file__).resolve().parent.parent


LINK = r"""(?:\]\(|<img src=")(?!https?:)([^)"]+)"""


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def slug(heading):
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_simvars_page_lists_every_variable():
    page, simvars = read("docs/SIMVARS.md"), load_simvars()
    for v in simvars.values():
        assert f"| `{v.key}` | `{v.var}` | {v.unit} | {v.use} |" in page
    for profile in load_profiles(simvars):
        for key, (var, _unit) in profile.overrides.items():
            assert f"| `{key}` | `{var}` |" in page


def test_simvars_page_lists_every_event():
    page = read("docs/SIMVARS.md")
    for e in load_events().values():
        value = "" if e.value is None else f" with {e.value}"
        assert f"| `{e.key}` | `{e.event}`{value} | {e.use} |" in page
    for profile in load_profiles(load_simvars()):
        for command, event in profile.events.items():
            assert f"| `{command}` | `{event}` |" in page


def test_api_page_lists_every_telemetry_field():
    page = read("docs/API.md")
    assert [f.name for f in fields(Telemetry) if f'"{f.name}"' not in page] == []


def test_setup_guide_has_the_firewall_command_of_the_check():
    assert firewall_command([8420, 8443]) in read("docs/SETUP.md")


def test_api_page_lists_every_endpoint():
    app = create_app(lambda s, st: MockSource(s, st), mock=True)
    real = {
        f"{method.upper()} {re.sub(r'{.+?}', '{id}', path)}"
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }
    page = read("docs/API.md")
    listed = set()
    for heading in re.findall(r"^### ([A-Z]+ /api/.+)$", page, re.M):
        method = heading.split()[0]
        listed |= {f"{method} {path}" for path in re.findall(r"/api/[^ ?]+", heading)}
    assert listed == real
    assert [name for name in Settings.model_fields if f'"{name}"' not in page] == []


def test_configuration_page_lists_every_option(capsys):
    with pytest.raises(SystemExit):
        parse_args(["--help"])
    options = set(re.findall(r"--[a-z][a-z-]+", capsys.readouterr().out)) - {"--help"}
    page = read("docs/CONFIGURATION.md")
    assert len(options) > 15 and [o for o in options if f"`{o}`" not in page] == []


def test_user_guide_names_things_as_the_page_does():
    parts = [WEB_DIR / "index.html", *(WEB_DIR / "js").glob("*.js")]
    page = " ".join(" ".join(p.read_text(encoding="utf-8").split()) for p in parts)
    bold = re.findall(r"\*\*(.+?)\*\*", read("docs/USER_GUIDE.md"), re.S)
    assert len(bold) > 30 and [b for b in bold if " ".join(b.split()) not in page] == []


def test_version_is_documented():
    assert f"## [{__version__}]" in read("CHANGELOG.md")
    assert f"version-{__version__}-" in read("README.md")


def test_internal_links_work():
    pages = [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]
    broken = []
    for page in pages:
        for link in re.findall(LINK, page.read_text(encoding="utf-8")):
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            if not target.exists():
                broken.append(f"{page.name}: {link}")
            elif anchor:
                headings = re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)
                if anchor not in map(slug, headings):
                    broken.append(f"{page.name}: {link}")
    assert broken == []
