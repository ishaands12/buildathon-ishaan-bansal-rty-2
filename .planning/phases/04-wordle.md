# Phase 4 · Wordle plugin

Discuss: the hidden answer stays in the adapter. Lookahead uses only the candidate set and returns unlabeled partition sizes.
Plan: adapter, original word bank, registry entry, and dashboard rows. Check SHA-256 across every harness source file before and after.

Before:

```
5a5aefb158d207fc51bf90c618b69ccb0fe868583cb8cb75f9243a32c0f17aa5  harness/agent_loop.py
deeea7e8cf7ac451b2e0a9681d19d037db925f1cb39964dff4fcb0e945dbdb93  harness/events.py
35d7916e390b7b8352af5df1c8b22e0748f1cf7de833af2c48dee40d9a4328dc  harness/guardrails.py
fcf3b6fe8641ff043d0ceb72a9c74b4209eba47f5e1592f0e5cb737c9bcbcc94  harness/memory.py
e27a10e7126a0135e2335ca75ec5c1261227b0be9e1c74e69e508c48ad81df86  harness/model.py
5cca9e263ff74f51df1d0a27a7c3a1828f9aae17754bae25d2d7e9c425e0ba2d  harness/tools.py
e32905f045c2580612a8125a8b3133bc35b93852bb3af9261f19dc9698f29130  harness/verifier.py
```

Verified: all seven harness hashes matched the pre-Wordle snapshot. The unchanged loop solved the seeded game in three guesses. Chromium showed rows and terminal feedback. Tests checked identical lookahead for two answers on the same public state across every legal opening guess, absence of words in previews, duplicate handling, strict candidate shrinkage, and a saved lesson.
