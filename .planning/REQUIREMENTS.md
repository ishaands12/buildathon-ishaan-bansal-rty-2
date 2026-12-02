# REQUIREMENTS
Priority: M = must (demo fails without it), S = should, X = stretch (do not start).

## Tools and games
- R1 (M) GameInterface in games/base.py: get_state, legal_moves, apply_move, simulate_move. Same signatures for every game.
- R2 (M) 2048 engine in plain Python (~80 lines). simulate_move runs on a copy (real lookahead).
- R3 (M) Tool schemas identical across games:
  - get_state() -> {game, board|feedback, score, move_count, strategy_note}
  - legal_moves() -> {moves:[...]}
  - apply_move(move) -> {ok, new_state, reward_delta} or {ok:false, error:{type, hint}}
  - simulate_move(move) -> {resulting_state, reward_delta}
  - update_strategy(note)
- R4 (S) Wordle adapter behind the same interface. legal_moves returns remaining candidates. simulate_move returns candidate-partition sizes (entropy). Never leaks the answer.

## Loop and guardrails
- R5 (M) Agent loop per the spec pseudocode, with step BUDGET per game.
- R6 (M) Illegal moves rejected with structured errors; model never moves pieces itself.
- R7 (M) Must-simulate rule before risky moves (2048: any move that could disturb the max tile).
- R8 (M) Verify-after-move (GSD style): after apply_move, the verifier checks the new state matches the harness's own expected result and score delta is consistent. Mismatch is logged as VERIFY_FAIL to the dashboard.
- R9 (M) Self-healing: on 3 consecutive failures, inject "change strategy_note" and reset counter. Also detect score plateau and wasted Wordle guesses.
- R10 (M) Critic pass every 10 moves: restate or change strategy_note.

## Memory
- R11 (M) strategy_note persisted to state/notes/<game>.md after every update_strategy call.
- R12 (M) Each new game run starts with a fresh context and loads only: skill SKILL.md + that game's notes file.
- R13 (S) Between runs, a short "lessons" line is appended to the notes file (what worked, what failed). Shows improvement across games in the demo.

## Dashboard (the demo, build early)
- R14 (M) One page, FastAPI + WebSocket. Live board (2048 grid / Wordle rows) beside a scrolling event feed.
- R15 (M) Event types and colors: TOOL_CALL (grey), LOOKAHEAD (blue), ERROR (red), STRATEGY (yellow), VERIFY_FAIL (red), RECOVERY (green), SCORE.
- R16 (M) Cross-log error fixing: when an ERROR or VERIFY_FAIL appears, the feed shows the intervention and the recovery next to it (linked by event id), so judges see the catch and the fix in one place.
- R17 (S) Per-game tabs or selector, proving the dashboard is game-agnostic.

## Evals
- R18 (M) evals/compare.py: bare model vs harness, 10 games each. Report avg score, illegal moves, recoveries.
- R19 (M) One summary slide/table generated from the eval output.

## Stretch (X, do not start)
- R20 Chess skill behind same interface (needs rules engine). MCTS, more games, tournament mode.
