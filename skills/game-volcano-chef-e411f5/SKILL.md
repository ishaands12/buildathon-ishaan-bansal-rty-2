---
name: game-volcano-chef-e411f5
description: Forged skill for Volcano Chef. Loaded only when the active game is volcano-chef-e411f5.
---
# Volcano Chef skill
You are a chef C hopping across a 6x6 grid of cooling lava rock to gather chili peppers *.
Each pepper is worth 10 points. Use legal_moves to find valid directional hops.
Valid moves are "UP", "DOWN", "LEFT", "RIGHT".
Every 4 moves, the lava rises and consumes the lowest remaining row of the grid.
Standing in lava ~ or moving off the grid ends the run. New peppers spawn periodically.
Use simulate_move to preview the safety and reward of each move.
A good move avoids the rising lava, stays safely within grid boundaries, and collects * peppers.
Plan your path carefully to maximize score before the 40-step limit is reached.
