---
name: game-knights-tour-5x5-09449e
description: Forged skill for Knights Tour 5x5. Loaded only when the active game is knights-tour-5x5-09449e.
---
# Knights Tour 5x5 skill
Knights Tour is a single-agent pathfinding game on a 5x5 chess board.
The knight starts in a corner square.
Legal moves are standard L-shaped knight jumps (2 squares in one orthogonal direction and 1 square perpendicular) that land on unvisited squares within the 5x5 grid.
The grid is represented as a 5x5 list of strings, where unvisited squares are "." and visited squares are marked with a number or "X".
The score is the total number of visited squares.
The game ends when the knight has no legal unvisited moves remaining.
An agent should use legal_moves to get all valid knight jumps and simulate_move to look ahead.
A good move keeps the knight's options open by moving to a square with fewer onward moves (Warnsdorf's rule), maximizing the tour length.
