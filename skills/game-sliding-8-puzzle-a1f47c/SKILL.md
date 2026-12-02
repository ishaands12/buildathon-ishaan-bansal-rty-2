---
name: game-sliding-8-puzzle-a1f47c
description: Forged skill for Sliding 8-Puzzle. Loaded only when the active game is sliding-8-puzzle-a1f47c.
---
# Sliding 8-Puzzle skill
The 8-puzzle is a sliding puzzle played on a 3x3 grid with tiles numbered 1 to 8 and one empty space (represented as 0 or empty).
The goal is to arrange the tiles into their home positions: 1, 2, 3 in the top row, 4, 5, 6 in the middle row, and 7, 8, 0 in the bottom row.
Legal moves are 'up', 'down', 'left', and 'right', which move the empty space in the corresponding direction.
Use `legal_moves()` to find all valid moves for the empty space and `simulate_move(move)` to look ahead without altering the live game state.
A good move increases the number of tiles in their home position or decreases the total Manhattan distance of tiles from their home targets.
The game ends when all 60 steps are used or if the puzzle is fully solved (though moves continue until step limit or naturally).
