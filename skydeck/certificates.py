"""Creates the certificates for HTTPS.

Browsers trust a certificate only if a known authority signed it, and no public
authority signs addresses on a home network. So SkyDeck makes its own small
authority, which the user installs once on each device. It signs the certificate
of the server, which has to be renewed whenever the address of the PC changes.

The authority is limited to private addresses and the name of this PC. Even
someone who steals its key could not imitate a website on the internet with it.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import socket
import ssl
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

log = logging.getLogger(__name__)

AUTHORITY_DAYS = 3650
SERVER_DAYS = 365  # Apple devices refuse more than 825.
RENEW_BEFORE = timedelta(days=30)
PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
LOOPBACK = ipaddress.ip_network("127.0.0.0/8")

Pair = tuple[x509.Certificate, ec.EllipticCurvePrivateKey]


def _names() -> list[str]:
    name = socket.gethostname().lower()
    return ["localhost", name, f"{name}.local"]


def _load(folder: Path, name: str) -> Pair | None:
    """Read a certificate and its key; None if missing, damaged or about to expire."""
    try:
        certificate = x509.load_pem_x509_certificate((folder / f"{name}.crt").read_bytes())
        key = serialization.load_pem_private_key((folder / f"{name}.key").read_bytes(), None)
    except FileNotFoundError:
        return None
    except ValueError:
        log.warning("The HTTPS file %s is damaged and will be replaced", name)
        return None
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        return None
    if key.public_key() != certificate.public_key():
        return None
    if certificate.not_valid_after_utc - datetime.now(UTC) < RENEW_BEFORE:
        return None
    return certificate, key


def _save(folder: Path, name: str, pair: Pair) -> None:
    certificate, key = pair
    folder.mkdir(parents=True, exist_ok=True)
    secret = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    # On Windows the folder in the user profile is already private to the user.
    with open(folder / f"{name}.key", "wb", opener=lambda p, f: os.open(p, f, 0o600)) as file:
        file.write(secret)
    (folder / f"{name}.crt").write_bytes(certificate.public_bytes(serialization.Encoding.PEM))


def _builder(subject: str, key: ec.EllipticCurvePrivateKey, days: int) -> x509.CertificateBuilder:
    now = datetime.now(UTC)
    return (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        # The clock of a phone may be a little behind.
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=days))
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
    )


def _create_authority(names: list[str]) -> Pair:
    key = ec.generate_private_key(ec.SECP256R1())
    title = f"SkyDeck on {socket.gethostname()}"[:64]
    allowed: list[x509.GeneralName] = [x509.DNSName(n) for n in names]
    allowed += [x509.IPAddress(n) for n in (*PRIVATE_NETWORKS, LOOPBACK)]
    usage = dict.fromkeys(
        ("digital_signature", "content_commitment", "key_encipherment", "data_encipherment",
         "key_agreement", "encipher_only", "decipher_only"), False,
    )  # fmt: skip
    certificate = (
        _builder(title, key, AUTHORITY_DAYS)
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, title)]))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), True)
        .add_extension(x509.KeyUsage(**usage, key_cert_sign=True, crl_sign=True), True)
        .add_extension(x509.NameConstraints(allowed, None), True)
        .sign(key, hashes.SHA256())
    )
    return certificate, key


def _create_server(authority: Pair, names: list[x509.GeneralName]) -> Pair:
    issuer, issuer_key = authority
    key = ec.generate_private_key(ec.SECP256R1())
    identifier = issuer.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value
    certificate = (
        _builder("SkyDeck", key, SERVER_DAYS)
        .issuer_name(issuer.subject)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
        .add_extension(x509.SubjectAlternativeName(names), False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(identifier), False
        )
        .sign(issuer_key, hashes.SHA256())
    )
    return certificate, key


def _allows(authority: x509.Certificate, names: list[str]) -> bool:
    """Whether the authority may sign for the current name of this PC."""
    limits = authority.extensions.get_extension_for_class(x509.NameConstraints).value
    permitted = {n.value for n in limits.permitted_subtrees or [] if isinstance(n, x509.DNSName)}
    return set(names) <= permitted


def _covers(server: x509.Certificate, authority: x509.Certificate, names: set[object]) -> bool:
    """Whether the authority signed this certificate for all of these names."""
    try:
        server.verify_directly_issued_by(authority)
    except Exception:  # The library documents three unrelated exception types.
        return False
    known = server.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return names <= {n.value for n in known}


def prepare(folder: Path, addresses: Iterable[str]) -> Path:
    """Make sure that there are valid certificates for this PC.

    Args:
        folder: Where the certificates and their private keys are kept.
        addresses: IP addresses that browsers use to reach this PC.

    Returns:
        The certificate of the authority, which devices have to trust.
    """
    names = _names()
    authority = _load(folder, "authority")
    if authority is None or not _allows(authority[0], names):
        log.info("Creating a new HTTPS certificate. Install it on each device")
        authority = _create_authority(names)
        _save(folder, "authority", authority)
    parsed = [ipaddress.ip_address(a) for a in ("127.0.0.1", *addresses)]
    ips = [
        ip
        for ip in dict.fromkeys(parsed)
        if ip.version == 4 and any(ip in n for n in (*PRIVATE_NETWORKS, LOOPBACK))
    ]
    server = _load(folder, "server")
    if server is None or not _covers(server[0], authority[0], {*names, *ips}):
        wanted = [*map(x509.DNSName, names), *map(x509.IPAddress, ips)]
        _save(folder, "server", _create_server(authority, wanted))
        log.info("HTTPS certificate issued for %s", ", ".join(map(str, ips)))
    return folder / "authority.crt"


def server_context(folder: Path) -> ssl.SSLContext:
    """Return the TLS settings of the server, after ``prepare``."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(folder / "server.crt", folder / "server.key")
    return context


def fingerprint(certificate: Path) -> str:
    """Return the SHA-256 fingerprint, as devices show it."""
    loaded = x509.load_pem_x509_certificate(certificate.read_bytes())
    return loaded.fingerprint(hashes.SHA256()).hex(":").upper()
