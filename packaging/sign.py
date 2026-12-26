r"""Signs dist/SkyDeck.exe with a code-signing certificate, if one is set up. Skips it otherwise.

Usage: ``python packaging/sign.py [path to the .exe]``, after PyInstaller and before the smoke test.

Set one of these environment variables to sign:

- ``SKYDECK_SIGN_THUMBPRINT``: SHA-1 thumbprint of a code-signing certificate in the user's
  certificate store (``Cert:\CurrentUser\My``), such as an OV or EV certificate.
- ``SKYDECK_SIGN_ARGS``: the options of ``signtool sign`` that choose the certificate, for a
  service such as Azure Trusted Signing:
  ``/dlib <folder>\Azure.CodeSigning.Dlib.dll /dmdf <file>.json``.

Optional: ``SKYDECK_SIGNTOOL`` (path of signtool.exe, else it is searched in the Windows SDK) and
``SKYDECK_TIMESTAMP_URL``. A self-signed certificate is not worth it: Windows trusts it no more
than an unsigned file. See docs/DEVELOPMENT.md.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "dist" / "SkyDeck.exe"
TIMESTAMP_URL = "http://timestamp.acs.microsoft.com"
KITS = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Windows Kits/10/bin"


class SigningError(Exception):
    """Signing was asked for but did not work."""


def choice(environment: dict[str, str]) -> list[str] | None:
    """Return the signtool options that choose the certificate, or None to not sign."""
    thumbprint = environment.get("SKYDECK_SIGN_THUMBPRINT", "").replace(" ", "").strip()
    if thumbprint:
        return ["/sha1", thumbprint]
    extra = environment.get("SKYDECK_SIGN_ARGS", "").strip()
    if extra:
        return [part.strip('"') for part in shlex.split(extra, posix=False)]
    return None


def find_signtool(environment: dict[str, str]) -> str:
    """Return the path of signtool.exe, the newest of the Windows SDK if not given."""
    given = environment.get("SKYDECK_SIGNTOOL")
    if given:
        return given
    found = shutil.which("signtool")
    if found:
        return found
    candidates = sorted(KITS.glob("*/x64/signtool.exe")) if KITS.is_dir() else []
    if not candidates:
        raise SigningError(
            "signtool.exe is missing. Install the Windows SDK, or set SKYDECK_SIGNTOOL."
        )
    return str(candidates[-1])


def commands(signtool: str, chosen: list[str], exe: Path, timestamp: str) -> list[list[str]]:
    """Return the commands that sign the file and then check the signature."""
    sign = [signtool, "sign", *chosen, "/fd", "SHA256", "/tr", timestamp, "/td", "SHA256", str(exe)]
    return [sign, [signtool, "verify", "/pa", str(exe)]]


def sign(exe: Path, environment: dict[str, str]) -> bool:
    """Sign and verify the file.

    Returns:
        Whether it was signed; False if no certificate is set up.

    Raises:
        SigningError: If signing was asked for and failed.
    """
    chosen = choice(environment)
    if chosen is None:
        return False
    if not exe.is_file():
        raise SigningError(f"{exe} does not exist. Build it first.")
    timestamp = environment.get("SKYDECK_TIMESTAMP_URL", TIMESTAMP_URL)
    for command in commands(find_signtool(environment), chosen, exe, timestamp):
        if subprocess.run(command, check=False).returncode != 0:
            raise SigningError(f"{command[1]} failed. The .exe must not be published like this.")
    return True


def main() -> int:
    """Run the command line."""
    exe = Path(sys.argv[1]) if len(sys.argv) > 1 else EXE
    try:
        signed = sign(exe, dict(os.environ))
    except SigningError as error:
        print(f"Not signed: {error}")
        return 1
    print("Signed and verified." if signed else "Not signed: no certificate is set up. Skipped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
