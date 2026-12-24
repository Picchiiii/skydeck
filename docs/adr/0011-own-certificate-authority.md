# 0011: An own certificate authority for HTTPS

Status: accepted, 2026-12-25

## Context

[HTTPS is optional](0006-http-by-default.md), but it needs a certificate that phones accept. Public authorities do not
sign private addresses. A service with a public domain name would work without setup on the phone, but it needs internet
access, an account and a name that points to a home network. A plain self-signed certificate has to be accepted again
whenever the address of the PC changes, and browsers then still refuse offline pages.

## Decision

SkyDeck creates its own authority with the `cryptography` package on the first start with `--https`. The user installs
its certificate once on each device. It signs a server certificate for the current addresses, valid for a year, and
SkyDeck renews that one by itself at start-up.

- The authority may only sign for private addresses, `localhost` and the name of the PC. This limit is part of its
  certificate and marked critical, so a stolen key cannot be used to imitate websites.
- The private keys stay in `%LOCALAPPDATA%\SkyDeck\https`. No endpoint serves them.
- HTTPS runs on a second port. HTTP stays on, because a device needs it to fetch the certificate.

## Consequences

A changed address needs nothing on the phones, only a restart of SkyDeck. A renamed PC gets a new authority, which has to
be installed again. The certificate travels over HTTP, so the start-up window shows its fingerprint for comparison.
HTTP requests are still not encrypted, also while HTTPS is on: enter the PIN on the HTTPS page.
