# What I’ve done on Drizzy

I built Drizzy for RTY Buildathon #2 as a game-agnostic agent harness. The idea is to give agents a reliable way to play games and give other developers a foundation for building games, replay tools, and strategy coaches.

## Hackathon build

- Published the [first commit](https://github.com/ishaands12/buildathon-ishaan-bansal-rty-2/commit/b1bb586e407268ee07ddab69f2b5569ce642c0d3) with the unchanged brief, start record, and README. Recreated the planning files and verified each phase in roadmap order.
- Built the shared game loop, legal-move checks, simulation, move verification, rollback, and a step budget. A deliberately corrupted result triggered `VERIFY_FAIL`, and the harness restored the board and random state before continuing.
- Added per-game skills and persistent strategy notes. Each run starts with fresh turn history, loads its game’s skill and notes, and records lessons for future runs.
- Ran a full seeded 2048 game in one command. It finished in **367 moves** with **5,280 points**, a **512 tile**, and zero illegal moves. Ran Wordle through the same harness, solved the seeded puzzle in three guesses, and verified that the simulation does not reveal the answer.
- Passed **all ten acceptance checks by 4:24 PM IST**, ahead of the 6:15 PM cutoff. Automated the **two-minute demo** with Playwright and ffmpeg. It shows the typewriter intro, live recovery, Wordle switch, and benchmark end card. [Acceptance checks](.planning/ACCEPTANCE.md) · [Demo video](out/final.mp4)

## Game and tool building

- Expanded the catalog to **five games**: 2048, Wordle, Line Four, Mine Survey, and The Lantern Archive. The game adapters own their rules, and the shared loop handles execution and verification.
- Built **Quest Studio** so creators can compose rooms, keys, locked paths, hazards, energy costs, and exit objectives. The builder checks that an exit is reachable. Each custom run saves its blueprint for replay and remixing.
- Exposed a **versioned HTTP and WebSocket API** for runs, events, replay, and cross-chat. Built the Replay Inspector against that API as an example of a tool others can build on top of Drizzy.
- Added a **QM sandbox tool and skill** for inspecting replays, reading threads, and posting event-linked replies. Verified that a reply sent through the local bridge appeared in the dashboard. [QM integration](integrations/qm/README.md)

## Telemetry and learning

- Reviewed cIAo’s Service Monitor and adapted its source, timestamp, severity, and filtering patterns. The Drizzy dashboard puts the live board, component logs, and cross-chat side by side. Clicking a chat reference highlights its log row in the same view, including for saved runs.
- Linked the events behind a recovery. The demo follows the rejected move in Guardrails, the strategy update in Memory, and the successful recovery in Coach.
- Made policy trials traceable to the preceding run. Rejected proposals, stalled progress, or the completion event guide which candidate to test next. The harness compares it against the active policy on three fixed seeds, promotes only on improvement without regression, and keeps rollback available.

## Measured results

| 2048 condition | Runs | Average score | Illegal moves |
|---|---:|---:|---:|
| Bare model | 10 | 2,096.4 | 29 |
| Model + harness | 10 | 4,835.6 | 0 |

Both conditions used one-shot Gemini 3.5 Flash-Lite plans and the same starting seeds. One harness run reached the attempt cap. The 25-test suite covered game rules, hidden-state isolation, recovery, the builder, cross-chat, and policy evidence. [Benchmark table](evals/slide.md) · [Raw results](evals/results.json)

## Current status

The expanded dashboard runs locally on [port 8767](http://127.0.0.1:8767). I added a Dockerfile and QM deployment-layer files. Public hosting and an end-to-end run inside a live QM instance are pending. The public GitHub repo is at the original start commit, and the expanded build remains local. [Setup and deployment notes](README.md)
