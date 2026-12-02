---
name: game-five-by-five-connect-four-de64f6
description: Forged skill for Five By Five Connect Four. Loaded only when the active game is five-by-five-connect-four-de64f6.
---
# Five By Five Connect Four skill
This is a Connect Four variant played on a 5x5 grid with gravity.
The player moves first, and after each valid move, a random opponent immediately makes a random legal move.
Valid moves are column numbers as strings: "0", "1", "2", "3", "4".
A player wins by placing four of their pieces in a horizontal, vertical, or diagonal line.
The player uses 'X' and the opponent uses 'O'.
An agent should use legal_moves to get valid columns and simulate_move to look ahead.
A good move creates or extends potential four-in-a-row lines while blocking opponent threats.
The game ends in a win, loss, or draw within step_budget.
