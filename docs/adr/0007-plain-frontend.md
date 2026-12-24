# 0007: Frontend without framework or build step

Status: accepted, 2026-12-25

## Context

The frontend shows values that change up to 30 times per second on phones, and the project should be easy to change without a Node.js installation.

## Decision

Use plain HTML, CSS and JavaScript modules served as static files. Bundle fonts and libraries instead of loading them from the internet.

## Consequences

There is nothing to compile, and the page works offline. Shared UI logic has to be structured by hand as the app grows.
