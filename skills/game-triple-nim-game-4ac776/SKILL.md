---
name: game-triple-nim-game-4ac776
description: Forged skill for Triple Nim Game. Loaded only when the active game is triple-nim-game-4ac776.
---
# Triple Nim Game skill
Nim is a classic mathematical game of strategy played with piles of stones.
The game starts with three piles containing 3, 5, and 7 stones respectively.
Players take turns removing any positive number of stones from a single pile.
In this variant, the player who takes the very last stone wins the game.
The environment simulates an opponent who randomly picks a legal pile and takes a random positive number of stones from it.
Legal moves are strings formatted as "pile_index number" (e.g. "0 2" to take 2 stones from pile 0).
Use `legal_moves` to see all valid pile and quantity pairs.
Use `simulate_move` to test moves and `rank_preview` to evaluate the resulting board state.
A good move leaves the XOR sum (nim-sum) of the pile sizes at zero, or minimizes it to force a winning position.
