# Phase 2 · Dashboard

Discuss: stream public snapshots to a seeded dashboard, using the same event contract for any adapter.
Plan: event bus, tool and loop events, FastAPI WebSocket replay, and a live Chromium gate for board changes, scrolling, and red errors.

Verified: the actual Uvicorn server streamed two different boards to Chromium during the same game. Chromium checked the error's red text color and feed scrolling.
