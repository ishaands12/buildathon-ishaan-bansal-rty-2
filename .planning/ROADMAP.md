# ROADMAP (4-hour window, Wed Dec 2, 3:00-7:00 PM)
Each phase: discuss (1-2 min, read the goal), plan (read the tasks), execute, verify (gate must pass before moving on). If a gate fails 20 min over budget, cut scope using the cut list at the bottom.

| Phase | Time | Goal | Reqs |
|---|---|---|---|
| 0 Prep (do tonight/early tomorrow) | before 3:00 | Repo, venv, API key works, scaffold copied | none |
| 1 Core + 2048 | 3:00-3:45 | Agent plays one legal 2048 game, no smarts | R1 R2 R3 R5 R6 |
| 2 Dashboard | 3:45-4:30 | Live board + event feed streaming | R14 R15 |
| 3 Smarts + self-healing | 4:30-5:30 | MILESTONE: 2048 end to end with skill, simulate, guardrails, verify, healing | R7 R8 R9 R10 R11 R12 R16 |
| 4 Wordle skill | 5:30-6:15 | Pluggability proven live | R4 R17 R13 |
| 5 Evals | 6:15-6:30 | Bare vs harness, 10 games each | R18 R19 |
| 6 Polish + rehearse | 6:30-7:00 | No new features | demo |

## Phase 0: Prep
- Discuss: nothing to decide. Everything is settled in PROJECT.md.
- Plan/Execute: pip install litellm fastapi uvicorn websockets; set API key; copy this scaffold; make a one-call model smoke test; commit.
- Verify: one litellm call returns text; uvicorn starts a hello page.

## Phase 1: Core + 2048 (3:00-3:45)
- Plan: games/base.py -> games/game2048.py -> harness/tools.py (5 tools) -> harness/agent_loop.py (spec loop, BUDGET=200).
- Execute: write the interface first, then the engine, then wire tools. Model gets legal_moves and picks.
- Verify (gate): a script runs one full game; zero crashes; apply_move on an illegal move returns {ok:false,error}; simulate_move does not mutate the real board (assert board equal before and after).

## Phase 2: Dashboard (3:45-4:30)
- Plan: harness/events.py (emit(type, payload) -> asyncio queue) -> dashboard/server.py (WebSocket /ws) -> static/index.html (board left, feed right).
- Execute: emit an event from every tool call and every loop branch first, render second. Plain JS, no framework.
- Verify (gate): run a game, watch it live in the browser: board updates per move, feed scrolls, errors show red (inject a fake illegal move to test). Do not skip this phase.

## Phase 3: Smarts + self-healing, MILESTONE (4:30-5:30)
- Plan: skills/game-2048/SKILL.md loader -> guardrails.py (must-simulate, budget) -> verifier.py -> memory.py (notes file load/save) -> critic every 10 moves -> failure counter and plateau detector.
- Execute order: skill prompt, then must-simulate, then memory persistence, then verify, then self-healing and RECOVERY events linked to the triggering ERROR.
- Verify (gate, all must pass): (a) 3 forced illegal moves trigger a visible strategy rewrite and RECOVERY event; (b) strategy note file changes on disk; (c) a second run starts fresh and prints the loaded notes; (d) a game reaches at least 512 (anything lower, tune prompt once, then move on); (e) VERIFY_FAIL fires when you deliberately corrupt a score delta.
- If at 5:30 this fails, freeze scope and still go to Phase 4 with what works.

## Phase 4: Wordle skill (5:30-6:15)
- Plan: skills/game-wordle/SKILL.md -> games/wordle.py implementing GameInterface -> words.txt -> dashboard Wordle rows view.
- Execute: change zero harness files if possible. Any harness edit means the interface leaked; note it and fix the interface, not the loop.
- Verify (gate): same agent_loop.py runs Wordle by switching one argument; candidates shrink every guess; simulate_move never reveals the answer (grep the output); dashboard shows rows live.

## Phase 5: Evals (6:15-6:30)
- Plan: evals/compare.py runs bare (no tools, model proposes raw moves, harness only counts illegal ones) vs harnessed, 10 games each on 2048 (Wordle optional if time).
- Execute: run in parallel, log to evals/results.json, print the winning-slide table.
- Verify (gate): table shows avg score, illegal moves, recoveries for both. Numbers come from the file, not memory.

## Phase 6: Polish + rehearse + video (6:30-7:00)
- Video: coding agent writes record.py per .planning/VIDEO.md (intro page, seeded-run capture, cards, ffmpeg stitch). Record during Phase 5 evals footage if ahead.
- No new features. Rehearse the 3-minute demo twice (script below). Have a recorded fallback run in case the API fails.

## Cut list if behind (cut in this order)
1. Wordle tabs/selector (R17). 2. Lessons line (R13). 3. Plateau detector (keep the 3-failure trigger). 4. Wordle evals (keep 2048 evals). Never cut: dashboard, self-healing, memory, evals.

## Demo script (3 min)
1. Pitch line (15s). 2. Live 2048 run with trace, point to a caught error and its recovery (60s). 3. Switch to Wordle with no harness code change: "each game is a skill file" (30s). 4. Show notes file improved across runs (20s). 5. Winning slide: bare avg X, illegal Y vs harnessed 3X, zero illegal, recovered Z times (30s). 6. "A harness for harnesses: chess drops in next" (15s).
