# 0008: Co-pilot logic on the PC, speech in the browser

Status: accepted, 2026-12-25

## Context

Alerts could be computed in each browser or once on the PC. Phones sleep, reload and lose their connection. The
logbook must work even when no browser is open.

## Decision

Detect phases, landings and alerts on the PC. Browsers only show and speak the messages they receive. Whether to speak
is stored on each device.

## Consequences

All devices agree, flights are logged without a browser, and the logic can be tested in Python with simulated flights. An
alert is lost for a phone that is asleep when it happens, which is fine because alerts are useless when late.
