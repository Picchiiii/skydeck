# 0001: FastAPI and Uvicorn for the backend

Status: accepted, 2026-12-25

## Context

SkyDeck needs a web server with REST and WebSocket support. The available SimConnect library is written in Python.

## Decision

Use FastAPI on Uvicorn.

## Consequences

One process serves the page, the API and the live data. The app is asynchronous, so blocking SimConnect calls need their own thread.
