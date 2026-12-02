---
name: game-2048
description: Play 2048 through the harness tools. Loaded only when the active game is 2048.
---
# 2048 skill
You play 2048 by calling tools. Never invent a move; use legal_moves().
Always simulate_move() before a move that could disturb your max tile.

## Heuristics
- Keep the max tile in one corner.
- Keep rows and columns monotonic.
- Prefer moves that merge and keep the corner anchored.
- Avoid the move that pulls the max tile out of its corner unless it is the only legal move.

## Tools
get_state, legal_moves, apply_move(move in up/down/left/right), simulate_move(move), update_strategy(note).
Illegal moves return {ok:false, error:{type, hint}}. Read the hint, do not repeat the move.

## Critic (every 10 moves)
Restate your strategy_note or change it. If score plateaued, change it.

## Verify (harness side)
After apply_move: board sum increased by 2 or 4 (the spawned tile), score delta equals merged tile values.

## Notes file
Load state/notes/2048.md at start. Update it via update_strategy. Start each game with fresh context.
