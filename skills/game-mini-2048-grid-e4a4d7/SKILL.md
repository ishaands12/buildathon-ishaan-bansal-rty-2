---
name: game-mini-2048-grid-e4a4d7
description: Forged skill for Mini 2048 Grid. Loaded only when the active game is mini-2048-grid-e4a4d7.
---
# Mini 2048 Grid skill
Mini 2048 is played on a 3x3 grid.
Legal moves are "up", "down", "left", and "right".
When a move is chosen, all tiles slide as far as possible in that direction.
Adjacent tiles with the same value merge into a single tile with double the value.
A merge adds the new tile value to your score.
After a valid move, a new tile with value 2 spawns in a random empty cell.
If the grid is full and no adjacent tiles can merge, no moves remain and the game ends.
Use legal_moves() to get available sliding directions.
Use simulate_move(move) to test moves and evaluate their outcomes.
A good move maximizes your score, creates high-value tiles in a corner, and keeps large numbers organized.
