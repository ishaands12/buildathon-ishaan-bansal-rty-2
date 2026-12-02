# Drizzy · Prompt a game into existence, watch an agent play it

**Live link:** _add the deployed URL here before 7:00 PM_ · **Demo video:** _add the public video link here_

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/ishaands12/buildathon-ishaan-bansal-rty-2)

Drizzy is a game-agnostic agent harness with a builder agent on top: describe a game, the model writes it, guardrails check the code, the unchanged harness playtests it, and it is published for anyone to play and remix.

**RTY Buildathon #2 · Track 01 A popular game · Team Drizzy · Ishaan Bansal · roadtoycmu**

## Who this is for

People who want an AI agent to play or build a game hit the same wall: a model alone makes illegal moves, loses track of state, and cannot tell when its own output is wrong. That is a harness problem. Drizzy keeps the model's job small (propose a move, write a game) and gives the harness the jobs a model is bad at: legality, verification, rollback, memory, and testing. Because the core holds no game rules, the same loop that plays 2048 can playtest a game the model wrote a minute ago.

## Game Forge: the harness builds games

Open **Forge**, type a description such as "Tic-tac-toe on a 3×3 board against a random opponent", and watch five stages:

1. **Brief.** Content guardrails decline requests that involve protected traits, real-money stakes, or harm.
2. **Write.** The model writes one adapter module and one skill against a written contract (`games/forge.py`).
3. **Code guardrails.** Static analysis with an import allowlist. No file, network, `exec`, or dunder access.
4. **Playtest.** The unchanged harness runs 14 contract checks and plays three full seeded games in a time-limited subprocess.
5. **Retry or publish.** Failed checks go back to the model, up to four attempts. A game that never passes is not published.

Published games appear in the library, run live on the Play page with the same logs, verifier and recovery as 2048, and can be remixed with a follow-up prompt. Adding a forged game changes zero files in `harness/`. The Forge needs a model key (`HARNESS_API_KEY` or `GEMINI_API_KEY`). The repo ships two forged examples, Tic Tac Toe and Triple Nim, so the library works without one.

Limits: forged games are grid-based, single-agent from the harness's view, and capped at 300 moves. The static check and subprocess playtest reduce the risk of model-written code but are not a full sandbox.

## Pages

| Page | What it shows |
|---|---|
| `/` Overview | The idea, live counts, the loop, and the benchmark |
| `/forge` | Build or remix a game from a prompt and watch each stage |
| `/play` | Live board, component logs, linked error recovery, cross-chat |
| `/games` | Every game with its skill, source, and forge build log |
| `/runs` | Saved runs with summaries and replay |
| `/learning` | Benchmark, 1,000-game pilot, and live policy trials |
| `/harness` | Tools, memory, loop, guardrails, ethics checks, API |

## Run it

Set up Python dependencies in a virtual environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Run a full seeded 2048 game in one command. This path works offline and ends naturally at 5,280 points with a 512 tile.

```bash
python3 -m harness.agent_loop
```

Start the app and open http://127.0.0.1:8765. **Run error demo** injects three invalid proposals and shows the linked recovery. Select **wordle** and run again to switch games. **Stop** ends an active local run.

```bash
uvicorn dashboard.server:app --host 127.0.0.1 --port 8765
```

On a fresh machine the three setup lines above plus this one command are all that is needed. Play, replay, and the library work offline. Only the Forge and `--model` mode call a model.

Run Wordle or save separate fault-injection traces.

```bash
python3 -m harness.agent_loop --game wordle
python3 -m harness.agent_loop --demo-error --trace out/2048-recovery.jsonl
python3 -m harness.agent_loop --demo-corruption --trace out/2048-rollback.jsonl
```

## How the harness works

- **Tools.** Adapters expose state, legal choices, execution, and non-mutating simulation. Wordle previews return unlabeled partition sizes. Dashboard and HTTP Wordle runs pick the hidden word privately on the server, independent of the public seed. The seeded CLI path stays reproducible for offline tests.
- **Loop and guardrails.** The harness caps attempts, rejects illegal moves, requires previews for risky moves, and verifies each accepted outcome. A verification failure restores the board and random state.
- **Memory.** Each run loads its own skill and notes and starts with empty turn history. The critic prompt is read at the first critic pass. A critic checks progress, and the strategy tool persists changes to `state/notes/<game>.md`. Completed games leave a short lesson.
- **Trace.** The WebSocket streams moves, errors, strategy notes, and recovery. The recovery links back to the error and strategy intervention.

The dashboard and the default one-command run use deterministic ranked lookahead, with no model call, for reproducible footage. The saved benchmark used one-shot model plans. Use `--model` with a configured OpenAI-compatible provider to ask the model for move proposals and critic notes. Copy the settings from `.env.example` into an untracked `.env`. Keep API keys out of Git.

## Game workspace

The game selector includes 2048, Wordle, Line Four, Mine Survey, and The Lantern Archive. Quest Studio is a structured blueprint editor: creators compose rooms, keys, locked paths, energy costs, and exit objectives. Load the example, edit its JSON, and run it. The server rejects quests whose exit is unreachable. Each custom run saves its blueprint for remixing. It takes a JSON blueprint. Building a new game from a prose description is the Forge's job; an earlier judge probe that sent prose to Quest Studio failed with HTTP 422, which led to the Forge.

Cross-chat sits beside the live and saved component logs. Open an event link from chat to highlight its row. The incident summary connects the original error, the Memory strategy update, and the Coach recovery. Source counts, timestamps, severity, search, and Follow help navigate a run. The Player, Guardrails, Verifier, and Coach messages are generated by the application from component events. People and external tools can add replies through the API. Use `/docs` for the HTTP contract and subscribe to `/api/v1/events` for the shared live stream. Filter by event `run_id`.

After ordinary registered-game runs, rejected moves, stalled progress, or the completed-run event guide selection of an untested reward weight. The learning gate links back to those events and compares the candidate on three fixed seeds. Promotion requires an improvement on at least one seed and no score, rejected-move, or completion regression on any seed. Rejected trials stay visible. Roll back a promoted policy from the workspace. This is a tested promotion and rollback mechanism, and it has yet to produce an improvement: in the 1,000-game 2048 pilot the gate tested four candidates, rejected all four, and the paired score gain was zero. The benchmark below measures the benefit of having the harness, separately from learning across runs. Custom quests run independently of the registered game's trials.

For deployment, build the Dockerfile and run a single instance with an attached writable volume at `/data` for SQLite and notes. Put an authenticated reverse proxy in front of the app for a shared deployment. The local demo server serves one shared workspace.

The [QM layer](integrations/qm/README.md) contains a sandbox command and skill that can read replays and participate in run conversations through the same API. The HTTP bridge was tested against the local API. Collaboration inside a live QM instance and public hosting are pending.

## Evals and verification

The ten paired seeds use one Gemini 3.5 Flash-Lite plan per seed and condition. The bare condition repeats the model's raw sequence. The harnessed condition ranks verified previews and uses the model's direction priority to break ties. One harness run reached its cap. The benchmark uses no injected failures.

```bash
python3 -m evals.compare
python3 -m pytest -q
```

## How we checked for bias and harm

Nothing in Drizzy ranks, scores, or simulates people. The harness accepts board and game data. The dashboard input tests reject gender, caste, religion, race, region, age, and disability fields. The demo only writes local game notes. Model requests use public game snapshots. The Forge declines prompts that mention protected traits, real-money stakes, or harm, and `tests/test_forge.py` checks that. `tests/test_ethics.py` checks the protected-field rejection. Any live run can be stopped by a person from the Play page.

Playwright and ffmpeg produce the two-minute MP4 from the local dashboard and recorded eval file. Install ffmpeg and ffprobe, then run:

```bash
python3 -m playwright install chromium
python3 record.py
```

Python games are original implementations. The app uses FastAPI, Uvicorn, the OpenAI Python SDK, python-dotenv, Playwright, ffmpeg, Google Fonts, and Gemini 3.5 Flash-Lite through its OpenAI-compatible API. Gate notes and replay commands are in [the planning folder](.planning/).
