---
name: game-wordle
description: Play Wordle through the harness tools. Loaded only when the active game is Wordle.
---
# Wordle skill
You play Wordle by calling tools. You never do letter arithmetic. The harness tracks all constraints and the remaining candidate words.
legal_moves() returns the current candidates. Use simulate_move(word) to pick the guess that splits the candidate set best (max information). apply_move() returns the color feedback; candidates shrink automatically.

## Rules for the agent
- Never guess a word outside legal_moves() unless the harness says a probe word is allowed.
- Prefer the guess with the smallest largest-partition from simulate_move.
- simulate_move returns partition sizes only. It never reveals the answer.

## Critic (every 10 moves; in Wordle, after every 2 guesses)
If the candidate count did not shrink by half, change strategy_note.

## Verify (harness side)
After apply_move: candidates are a strict subset of before; the actual guess is consistent with feedback rules (greens, yellows, grays, duplicate letters).

## Notes file
Load state/notes/wordle.md at start. Fresh context each game.
