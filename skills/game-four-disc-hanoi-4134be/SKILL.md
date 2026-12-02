---
name: game-four-disc-hanoi-4134be
description: Forged skill for Four Disc Hanoi. Loaded only when the active game is four-disc-hanoi-4134be.
---
# Four Disc Hanoi skill
Tower of Hanoi played with four discs across three pegs labeled A, B, and C.
The objective is to move all four discs to the target peg C.
A legal move is formatted as 'X>Y' where X and Y are distinct peg letters among A, B, and C, meaning move the top disc from peg X to peg Y.
You cannot place a larger disc onto a smaller disc.
Use `legal_moves()` to check all available moves at the current state.
Use `simulate_move(move)` to look ahead without altering the live game state.
A good move strategy follows recursive subproblems to transfer the stack efficiently while never putting a larger disc on a smaller one.
The game ends when all 4 discs are on peg C, or when the step budget of 60 moves is exhausted.
