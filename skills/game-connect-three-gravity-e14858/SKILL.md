---
name: game-connect-three-gravity-e14858
description: Forged skill for Connect Three Gravity. Loaded only when the active game is connect-three-gravity-e14858.
---
# Connect Three Gravity skill
Connect Three on a 4x4 grid with gravity. Players take turns dropping pieces into columns 1 through 4.
The agent goes first, and the opponent drops a piece into a random available column immediately after.
Legal moves are strings "1", "2", "3", "4" representing columns that are not completely full.
The game ends when a player gets three in a row (horizontally, vertically, or diagonally) or when the board is full.
Three in a row rewards +10 points. Using simulate_move, test column drops to find winning moves or block opponent threats.
Prefer moves that create three-in-a-row opportunities or block the opponent from winning on the next turn.
