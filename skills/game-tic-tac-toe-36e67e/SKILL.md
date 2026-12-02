---
name: game-tic-tac-toe-36e67e
description: Forged skill for Tic Tac Toe. Loaded only when the active game is tic-tac-toe-36e67e.
---
# Tic Tac Toe skill
Tic Tac Toe is a two-player game played on a 3x3 grid.
You play as 'X' and your opponent plays as 'O'.
Your goal is to get three of your marks in a row (horizontally, vertically, or diagonally).
Legal moves are strings representing empty grid coordinates, numbered 0 to 8 in row-major order (e.g., "0" to "8").
Use legal_moves to get all currently available empty squares and simulate_move to test potential moves.
A good move either immediately completes three-in-a-row to win, blocks the opponent from winning on their next turn, or takes the center/corner squares early to control the board.
The game ends when a player gets three in a row or the board is completely full (draw).
