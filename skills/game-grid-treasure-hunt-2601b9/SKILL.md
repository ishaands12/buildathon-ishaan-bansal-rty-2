---
name: game-grid-treasure-hunt-2601b9
description: Forged skill for Grid Treasure Hunt. Loaded only when the active game is grid-treasure-hunt-2601b9.
---
# Grid Treasure Hunt skill
Navigate a 6x6 grid for up to 30 steps to collect as many coins as possible.
The valid moves are "up", "down", "left", and "right".
Coins add 10 points and traps cost 5 points when stepped on.
Both coins and traps are visible on the grid.
Use legal_moves to get the list of valid directions from your current position.
Use simulate_move to look ahead and test potential paths without altering the live game.
A good move maximizes coin collection while strictly avoiding visible traps.
Plan your route efficiently to collect all available coins before the 30-step limit expires.
The game ends immediately when all coins are collected or when 30 steps have been completed.
