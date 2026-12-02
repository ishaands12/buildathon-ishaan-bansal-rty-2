# Phase 3 · Skills, verification, and recovery

Discuss: the harness restores rejected state and links each recovery to its original error and strategy edit. Adapters supply game-specific risk, scoring, and stall rules. The seeded mode works offline. The model receives public snapshots and previews.

Plan: skill loader, pre-move simulation, persisted note, verify and restore, then the critic and recovery. Use a temporary notes directory for deterministic tests.

Verified: the demo finished in 367 moves with a 512 tile, score 5280, three deliberately illegal proposals, and one linked recovery. Chromium checked the reciprocal links. A second run loaded its saved note and began at move zero. Deliberate score corruption triggered VERIFY_FAIL and restored board and RNG. The 2048 adapter uses a finite 600-attempt cap because the original 200-step prototype cannot reliably reach a 512 tile.
