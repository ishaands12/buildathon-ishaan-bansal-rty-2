---
name: game-mini-reversi-duel-a2f819
description: Forged skill for Mini Reversi Duel. Loaded only when the active game is mini-reversi-duel-a2f819.
---
# Mini Reversi Duel skill
Mini Reversi is played on a 6x6 board with black ('B') and white ('W') discs.
You play as 'B' and the opponent plays as 'W'.
A move is specified as a string 'row,col' (0-indexed) where you place your disc.
To be legal, the placement must trap at least one opponent disc between the new disc
and another of your discs in a straight line (horizontal, vertical, or diagonal),
flipping all trapped opponent discs to your color.
If you have no legal moves, you must move with 'pass'.
After your move, the opponent 'W' automatically makes a random legal move if available.
Use legal_moves to inspect valid placement coordinates and simulate_move to look ahead.
A good move maximizes your disc count while limiting opponent flip opportunities.
