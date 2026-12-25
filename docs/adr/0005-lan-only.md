# 0005: Enforce local network access in the app

Status: accepted, 2026-12-25. [0014](0014-away-through-tailscale.md) allows Tailscale devices to watch, if turned on.

## Context

SkyDeck listens on all network adapters so that phones can connect. A firewall alone does not stop a website, open in a browser on the same network, from sending requests to SkyDeck. That matters most once SkyDeck can control the simulator.

## Decision

Check three things on every request: the client address is private, the Host header is a private address or this PC's name, and the Origin header, if present, is SkyDeck itself.

## Consequences

Port forwarding, DNS rebinding and cross-site WebSocket connections are blocked. Custom domain names and VPNs that use shared address space (100.64.0.0/10) do not work.
