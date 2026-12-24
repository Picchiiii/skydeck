# 0009: SimBrief and weather through the PC, with the standard library

Status: accepted, 2026-12-25

## Context

SimBrief and aviationweather.gov could be called by each browser or by the PC. Browsers may not read answers from other
sites unless those allow it, and the co-pilot needs the plan and the weather when no browser is open. Python needs
either an HTTP package or its own `urllib`.

## Decision

The PC makes all requests, in `skydeck/online.py`, with `urllib` on a worker thread. Weather is kept for 5 minutes.

## Consequences

All devices share one plan, few requests go out, and there is no further dependency to install or update. The few
requests do not need the connection pooling of a dedicated package. The PC must be online for these features.
