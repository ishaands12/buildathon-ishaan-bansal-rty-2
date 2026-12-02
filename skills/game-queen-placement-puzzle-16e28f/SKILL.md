---
name: game-queen-placement-puzzle-16e28f
description: Forged skill for Queen Placement Puzzle. Loaded only when the active game is queen-placement-puzzle-16e28f.
---
# Queen Placement Puzzle skill
Place up to 6 queens on a 6x6 board one at a time so that no two attack each other.
The game is played on a 6x6 grid initially filled with empty cells represented as "".
A move is a string in the format 'row,col' where row and col are integers from 0 to 5.
legal_moves returns all currently empty cells that do not share a row, column, or diagonal with any existing queen.
simulate_move allows you to test placing a queen on a square without modifying the actual game.
rank_preview evaluates a simulated state, usually higher for more queens placed and more remaining legal moves.
The game ends when no safe squares are left or all 6 queens are successfully placed.
Score is the total number of queens currently on the board.
