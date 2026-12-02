# PROJECT: Game-Agnostic Agent Harness
Event: MU Buildathon, Wed Dec 2, 2026, 3:00-7:00 PM. Theme: Harnessing. Prize: Rs 25K (1st).
Core idea: Agent = Model + Harness.

## One-line pitch
A bare model loses at 2048 and fumbles Wordle. Our harness gives the same model lookahead, rule enforcement, memory and self-healing, and wins. Games are pluggable skills: the agent never touches rules, it calls tools.

## Settled decisions (do not reopen tomorrow)
1. 2048 is the primary game. Wordle is the pluggability proof.
2. The live logging dashboard with cross-log error fixing is the differentiator and the demo.
3. Strategy memory persists across games, stored in plain files (fresh context each game, only the notes file carries over).
4. Chess is a stretch goal. Pitch it as "drops in next". Never build it today.
5. "A harness for harnesses" is a pitch line for the pluggable interface. It is not something to build.
6. Stack stays minimal: Python 3, litellm (or provider SDK), fastapi + uvicorn + websockets, plain Python games. No build tooling.

## The 5 parts of a harness (architecture)
1. Tools: harness owns the game. Model calls get_state, legal_moves, apply_move, simulate_move, update_strategy.
2. Loop: state -> model -> proposed move -> harness validates -> execute -> new state -> repeat. Keep the loop dumb, feedback rich.
3. Memory: rolling summary + strategy_note, persisted to state/notes/<game>.md.
4. Guardrails: structured errors for illegal moves, step budget, must-simulate before risky moves.
5. Orchestration: per-game skill prompt + critic pass every 10 moves.

## GSD ideas used (gsd.build)
- Spec-driven: requirements and roadmap are files, written before code.
- Phase pipeline: discuss -> plan -> execute -> verify. Each phase below has all four, kept tiny.
- Skills: each game is a folder with SKILL.md, injected only when that game starts.
- File-based state: STATE.md for you, state/notes/*.md for the agent.
- Fresh context per run: each game starts empty, loads only its skill and its notes file.
- Verify after execute: both for you (phase gates) and in the runtime loop (every move is checked).

## Stack and layout
harness/ agent_loop.py tools.py memory.py guardrails.py verifier.py events.py
games/ base.py game2048.py wordle.py words.txt
skills/ game-2048/SKILL.md game-wordle/SKILL.md game-chess-STRETCH/SKILL.md (do not implement)
dashboard/ server.py static/index.html
evals/ compare.py
state/notes/ 2048.md wordle.md (agent strategy memory)
prompts/ critic.txt
.planning/ PROJECT.md REQUIREMENTS.md ROADMAP.md STATE.md phases/
