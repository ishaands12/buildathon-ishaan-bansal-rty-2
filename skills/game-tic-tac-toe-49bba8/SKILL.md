---
name: game-tic-tac-toe-49bba8
description: Forged skill for Tic Tac Toe. Loaded only when the active game is tic-tac-toe-49bba8.
---
# Tic Tac Toe skill
Tic-tac-toe is a two-player game played on a 3x3 grid.
You play as 'X' and your opponent is 'O'.
Your goal is to get three of your marks in a row horizontally, vertically, or diagonally.
Legal moves are strings representing empty squares in algebraic notation, from "a1" (top-left) to "c3" (bottom-right), where columns are 'a'-'c' and rows are '1'-'3'.
Use `legal_moves()` to see available empty squares and `simulate_move(move)` to preview outcomes.
After your valid move, the random opponent ('O') will immediately make a random legal move if the game is not yet over.
A good move secures three in a row, blocks the opponent from winning on their next turn, or takes the center square ("b2") and corners early on.
