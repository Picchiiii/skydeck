# Recipe for SkyDeck.exe. Run in the project folder:
#   .\.venv\Scripts\python -m PyInstaller --noconfirm packaging\skydeck.spec
"""PyInstaller recipe for the single-file Windows build."""

import re
import sys
import tempfile
from importlib import metadata
from pathlib import Path

import SimConnect
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
VERSION = re.search(r'"(.+)"', (ROOT / "skydeck/__init__.py").read_text().split("__version__")[1])[1]


def requirements(name, found):
    """Collect the packages that SkyDeck needs at run time, with everything they need."""
    from packaging.requirements import Requirement

    for text in metadata.requires(name) or []:
        requirement = Requirement(text)
        if requirement.marker and not requirement.marker.evaluate({"extra": ""}):
            continue
        if requirement.name.lower() not in found:
            found.add(requirement.name.lower())
            requirements(requirement.name, found)
    return found


def collect_licenses(folder):
    """Write one license file per bundled package, as most licenses demand."""
    texts = {
        "SkyDeck": [ROOT / "LICENSE"],
        "Mona Sans": [ROOT / "skydeck/web/fonts/LICENSE-MonaSans.txt"],
        "Leaflet": [ROOT / "skydeck/web/vendor/leaflet/LICENSE"],
        "Python": [Path(sys.base_prefix) / "LICENSE.txt"],
    }
    for name in requirements("skydeck", set()):
        package = metadata.distribution(name)
        files = [f for f in package.files if re.search(r"dist-info/.*(licen|copying)", str(f), re.I)]
        if not files:
            raise SystemExit(f"No license file found for {name}")
        texts[f"{package.name} {package.version}"] = [Path(f.locate()) for f in files]
    for title, files in texts.items():
        text = "\n\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files)
        (folder / f"{title}.txt").write_text(text, encoding="utf-8")


licenses = Path(tempfile.mkdtemp())
collect_licenses(licenses)

number = tuple(int(n) for n in VERSION.split(".")) + (0,)
texts = {
    "FileDescription": "SkyDeck",
    "ProductName": "SkyDeck",
    "FileVersion": VERSION,
    "ProductVersion": VERSION,
    "OriginalFilename": "SkyDeck.exe",
}
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=number, prodvers=number),
    kids=[
        StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in texts.items()])]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

analysis = Analysis(
    [str(ROOT / "skydeck/__main__.py")],
    pathex=[str(ROOT)],
    # A binary, not a data file, so that the C++ runtime it needs comes along.
    binaries=[(str(Path(SimConnect.__file__).with_name("SimConnect.dll")), "SimConnect")],
    datas=[
        (str(ROOT / "skydeck/data"), "skydeck/data"),
        (str(ROOT / "skydeck/web"), "skydeck/web"),
        (str(licenses), "licenses"),
    ],
    excludes=["PIL", "tkinter", "pytest", "_pytest", "pygments", "setuptools", "psutil"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="SkyDeck",
    icon=str(ROOT / "skydeck/web/icons/icon-512.png"),
    version=version_info,
    upx=False,  # Compressed programs look suspicious to antivirus software.
)
