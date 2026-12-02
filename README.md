# Drizzy · Prompt a game into existence, watch an agent play it

**Live link:** https://drizzy.onrender.com · **Demo video:** https://drizzy.onrender.com/demo.mp4 (also in this repo: [demo.mp4](dashboard/static/demo.mp4))

The free host sleeps when idle, so the first visit can take about a minute to wake.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/ishaands12/buildathon-ishaan-bansal-rty-2)

Drizzy is a game-agnostic agent harness with a builder agent on top. Describe a game and a model writes it, guardrails check the code, the unchanged harness playtests it, and it is published for an agent or a person to play and remix.

**RTY Buildathon #2 · Track 01 A popular game · Team Drizzy · Ishaan Bansal · roadtoycmu**

## The problem

**Who it is for:** someone with an idea for a small game and no engine, who asks a model to write it.

**What happens to them.** This is from our own build log on the day, not a hypothetical:

- We asked a model for tic-tac-toe. It wrote about 100 lines in three seconds. The code looked fine. It also called `__import__`, which a game has no reason to do.
- We asked a second model for a frog-hop puzzle. It wrote 123 clean-looking lines in 19 seconds. The board it returned was not a rectangle, so nothing could draw it.
- We asked a third model for the same puzzle. Two replies were not in a usable format, one used `setattr`, and after four attempts there was still no game.
- A fourth model, Gemini 3.5 Flash-Lite, passed first time on all 13 games in the shipped build log (`state/forged/builds.jsonl`).

So most drafts work and some do not, and **you cannot tell which by reading them.** Every one of the bad drafts above looked as plausible as the good ones. A person with no engine and no test suite finds out when the game crashes, hangs, or quietly cheats, and at that point they cannot tell whether the fault is in the idea, the prompt, or the code.

**Why it happens.** Writing a game is one model call. Knowing it works is not a writing problem at all: it needs the code inspected, the rules exercised, and full games played to the end. A model cannot do that for its own output by looking at it, and a faster model only produces unchecked games faster.

**Why it needs an agent with a harness.** Trust takes a loop that the model does not control: write, check the code against an allowlist, play three full games through a verifier, send the exact failures back, and publish only what passes. That loop caught all three cases above. The second was repaired on the next attempt; the third was never published. The same harness that keeps a model honest while it plays 2048 is what makes a game it wrote safe to hand to a player.

What we have not done: we did not interview users. The evidence here is our own build day, and three rejected drafts is a small sample.

## How the harness works

The core is seven small files in `harness/` with no rule of any game inside. Games plug in through `games/base.py`.

- **Tools** (`harness/tools.py`). Five tools with one schema for every game: `get_state`, `legal_moves`, `simulate_move`, `apply_move`, `update_strategy`. Simulation never changes the live game or its random state.
- **Guardrails** (`harness/guardrails.py`). Illegal moves are rejected before they touch the game. Risky moves must be simulated first. Every run has an attempt budget.
- **Verifier** (`harness/verifier.py`). Each move is first played on an isolated copy. If the live result differs, `VERIFY_FAIL` fires and the game and its random generator are restored.
- **Memory** (`harness/memory.py`). A run loads one skill and one notes file and starts with empty turn history. The strategy note and the last five lessons persist per game.
- **Loop** (`harness/agent_loop.py`). Propose, gate, verify, critique, recover. Three rejections or one verification failure trigger a strategy rewrite, and the next accepted move is logged as a recovery linked to its errors.

Four model roles sit around that core (`dashboard/agents.py`, `games/forge.py`). Each is a model call wrapped in checks it cannot skip.

| Role | What the model does | What holds it in check |
|---|---|---|
| **Player** | Reads the skill, strategy note, lessons and tool previews, then proposes a move | The harness gates and verifies the move; 30 calls per run, then ranked lookahead |
| **Coach** | Rewrites the strategy note, saves one lesson per run, answers chat questions | Answers from that run's events only; event links are validated |
| **Builder** | Writes a whole game and its skill in the Forge | Code guardrails and a playtest before anything is published |
| **Director** | Narrates to a player's style and remixes a game for them | Style is a fixed, readable rule over play behaviour; the remix goes through the Forge |

Ranked lookahead with no model call remains the default player, so runs are reproducible and work offline.

## Game Forge

Open **Forge**, type a description such as "Tic-tac-toe on a 3×3 board against a random opponent", and watch five stages:

1. **Brief.** Requests that involve protected traits, real-money stakes or harm are declined.
2. **Write.** The model writes one adapter module and one skill against a written contract.
3. **Code guardrails.** A static check: a module-member allowlist, no aliasing of modules, no file, process or reflection access, no handler that could swallow the step budget.
4. **Playtest.** The unchanged harness runs contract checks and plays three full seeded games in a separate process with a clean environment, resource limits and a time limit.
5. **Retry or publish.** Failed checks go back to the model, up to four attempts. A game that never passes is not published.

Adding a forged game changes zero files in `harness/`. The repo ships forged games so the library works without a model key, including Tic Tac Toe, Triple Nim, Lights Out, a sliding 8-puzzle, Tower of Hanoi, a knight's tour, Reversi and a personalised remix called Lighthouse Keepers Storm. Every build, passed or failed, is logged in `state/forged/builds.jsonl` and counted on the Overview page.

## Three ways to use a game

- **Watch** (`/play`). The agent plays live with a board, component logs and cross-chat. Choose ranked lookahead or "Model proposes moves". "Run error demo" injects three illegal proposals and shows the linked recovery. Type a question in cross-chat and the Coach answers from the run's events.
- **Play** (`/arcade`). A person plays any game. Their moves go through the same tools, guardrails and verifier. They can ask for a ranked hint, let the agent take a turn, or type an illegal move to see it refused.
- **Personalise** (the Director, on the Arcade page). It reads play style from behaviour (hints used, moves rejected, how often the agent played, results), narrates the game in that tone, and can rebuild the game for that player: difficulty set from their win rate, emphasis from their style, and a storyline that changes as they progress. The rebuild is a Forge remix, so it is playtested before it is published.

Messages labelled "model" in cross-chat are written by the model. Messages without that label are generated by the application from events.

## Pages

| Page | What it shows |
|---|---|
| `/` Overview | The problem, live counts, the loop, the benchmark |
| `/forge` | Build or remix a game from a prompt and watch each stage |
| `/play` Watch | Live board, component logs, error recovery, cross-chat with the Coach |
| `/arcade` Play | Play any game yourself, with hints and the Director |
| `/games` | Every game with its skill, source and forge build log |
| `/runs` | Saved runs with summaries and replay |
| `/learning` | Benchmarks, the learning experiment, live policy trials |
| `/harness` | Tools, memory, loop, guardrails, model roles, ethics checks, API |

## Evidence

All numbers are saved results, shown as recorded on the Learning page.

**1. Same model, with and without the harness** (`evals/fair-results.json`, `python3 -m evals.fair`). Ten paired 2048 seeds, one model call per proposal, 20 proposals per game, temperature 0.

| Arm | Mean score | Illegal proposals |
|---|---:|---:|
| Model alone | 78.0 | 5 |
| Model + harness | 105.6 | 0 |
| Harness, no model | 96.8 | 0 |
| Random legal moves | 89.2 | 0 |

Model + harness beat the model alone on 9 of 10 seeds (+27.6 points on average). What this does not show: the model's edge over plain ranked lookahead (+8.8, 4 wins, 2 losses, 4 ties) is within noise, games are cut at 20 proposals so scores are small, and there is one run per seed. This run used `qwen2.5-coder:7b` on local Ollama because the Gemini free-tier key allows 15 requests a minute, which could not fit 400 calls in the time available.

**2. Learning across runs** (`evals/learning-results.json`, `python3 -m evals.pilot`). The 2048 adapter exposes six named features of a move preview. After each game the learner proposes one changed weight; the candidate and the active policy replay the same seeds through the unchanged harness, and a candidate is promoted only if it wins on 24 confirmation seeds by at least two standard errors. Over a 300-game pilot the gate tested 53 candidates and promoted 2.

| 200 held-out seeds | Mean score |
|---|---:|
| Starting policy | 5,433 |
| Tuned policy | 9,258 |
| Paired gain | +3,825 (95% interval 3,407 to 4,224; 177 wins, 23 losses) |

What this does not show: it tunes a deterministic lookahead policy for 2048 only, with no model involved, and games stop at 600 moves, so many tuned games were still alive at the cap. A first attempt with a stricter three-seed gate promoted 0 of 4 candidates over 1,000 games; that result and the two faults found in it are on the Learning page.

**3. Earlier benchmark** (`evals/results.json`). Ten paired seeds with one Gemini plan per seed: 2,096.4 points and 29 illegal moves for the bare plan, 4,835.6 and 0 with the harness. The bare arm repeats a fixed 12-move sequence, so this mostly measures legal-move checks and lookahead. Experiment 1 is the fairer comparison.

## Run it

Python 3.11 or newer. On a fresh machine these four lines are all that is needed:

```bash
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn dashboard.server:app --host 127.0.0.1 --port 8765
# open http://127.0.0.1:8765
```

Watching, playing, replay and the library work offline. The Forge, the model player, the Coach and the Director need a model key: copy `.env.example` to `.env` and set `HARNESS_API_KEY`, `HARNESS_BASE_URL` and `HARNESS_MODEL` (any OpenAI-compatible provider; the live site uses OpenAI `gpt-4.1-mini`) or `GEMINI_API_KEY`. Keep keys out of Git.

One command runs a full seeded 2048 game on the harness in the terminal:

```bash
python3 -m harness.agent_loop                      # 5,280 points, 512 tile, 0 illegal moves
python3 -m harness.agent_loop --game wordle
python3 -m harness.agent_loop --demo-error --trace out/2048-recovery.jsonl
python3 -m harness.agent_loop --demo-corruption --trace out/2048-rollback.jsonl
python3 -m harness.agent_loop --model              # the model proposes moves
```

To deploy, use the Render button above (it reads `render.yaml` and the `Dockerfile`) and set `HARNESS_API_KEY`. Any Docker host with WebSocket support works.

## How we checked for bias and harm

- **No bias surface.** Nothing in Drizzy ranks, scores or simulates people by who they are. The harness accepts board and game data only. Run, chat, session and Director requests reject unknown fields, and tests confirm that gender, caste, religion, race, region, age and disability fields are refused (`tests/test_ethics.py`, `tests/test_agents.py`).
- **Personalisation without personal data.** The Director's profile holds play behaviour only: counts of moves, hints, rejections and results. The style label comes from fixed rules shown on the page, with no model involved, and the profile stays in the player's browser.
- **No harmful games.** The Forge declines prompts that mention protected traits, real-money stakes or harm (`tests/test_forge.py`).
- **Honest output.** Benchmarks are shown as saved, including a first learning attempt that found zero gain. The Coach is told to answer only from run events and to say when it cannot tell; an event link it invents is dropped.
- **Hidden information stays hidden.** Wordle previews return partition sizes only, and live Wordle picks its answer privately on the server.
- **A human can stop it.** Any live run can be stopped from the Watch page. The app spends no money and posts nowhere. It writes only local notes, run history and forged games.

## Limits

- Forged games are grid-based, single-agent from the harness's point of view, and capped at 300 moves. They are small puzzles and board games.
- Model-written code is checked statically, playtested in a resource-limited subprocess, and run live under an interpreter step budget. That is defence in depth, not a full sandbox. Run a shared deployment in a container, behind authentication if it is public for long.
- The Gemini free-tier key allows about 15 requests a minute. Under heavier use the Forge, model player, Coach and Director return a clear "provider unavailable" message and ranked lookahead keeps working.
- Collaboration inside a live [QM](https://github.com/yc-software/qm) instance is not verified. `integrations/qm` contains a bridge tested against the local API only.
- The Director narrates and remixes; it does not yet change a game while it is being played.

## Tests

```bash
python3 -m pytest -q
```

The suite covers game rules, hidden-state isolation, recovery and rollback, the Forge (unsafe code rejected, retry after rejection, nothing published on failure), the Arcade, the model roles with a scripted model, the Director, the benchmarks, and browser tests of the live dashboard.

## Built with

Python, FastAPI, Uvicorn, WebSockets, SQLite, the OpenAI Python SDK (OpenAI `gpt-4.1-mini` on the live site, Gemini 3.5 Flash-Lite and a local `qwen2.5-coder` during the build), python-dotenv, pytest, Playwright, ffmpeg, matplotlib and Google Fonts. All games are original implementations. Coding agents: Codex (GPT-6) for the start commit and the first build, then Claude Code. Everything in this repo was built on 2 December 2026 during the event.

Planning records, gate notes and the acceptance checklist are in [`.planning/`](.planning/).
