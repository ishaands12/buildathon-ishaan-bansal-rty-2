"""Forge a batch of example games through the real builder pipeline and log every attempt."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from games.forge import ForgeError, forge  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "state"
PROMPTS = [
    "A lights-out puzzle on a 5x5 grid: pressing a cell toggles it and its four neighbours. Start from a random solvable pattern. Win when all lights are off. Cap at 40 presses. Score is the number of lights off.",
    "A sliding 8-puzzle on a 3x3 grid. Moves are up, down, left, right for the blank. Score is the number of tiles in their home position. Cap at 60 moves.",
    "A treasure hunt on a 6x6 grid: move up, down, left or right for 30 steps. Coins add 10 points, traps cost 5. Coins and traps are visible. The game ends after 30 steps or when all coins are collected.",
    "Tower of Hanoi with four discs on three pegs. A move is 'A>B' style. Score is the number of discs on the last peg. Show the pegs as a grid. Cap at 60 moves.",
    "A knight's tour on a 5x5 board: the knight starts in a corner and each move must land on an unvisited square. Score is the number of visited squares. The game ends when no move is left.",
    "Connect three on a 4x4 board with gravity against a random opponent. Moves are column numbers 1 to 4. Three in a row wins 10 points. A full board is a draw.",
    "Snake on a 6x6 grid: moves are up, down, left, right. Eating an apple grows the snake and adds 5 points, then a new apple appears. Hitting a wall or yourself ends the game. Cap at 80 moves.",
    "Place queens on a 6x6 board one at a time so that no two attack each other. A move is 'row,col'. Score is the number of queens placed. The game ends when no safe square is left.",
    "A mini 2048 on a 3x3 grid: moves are up, down, left, right, tiles merge like 2048 and a new 2 appears after each move. Score is the sum of merged tiles. Cap at 120 moves.",
    "Reversi on a 6x6 board against a random opponent. A move is 'row,col' and must flip at least one disc. If you have no move you pass with 'pass'. Score is your disc count. The game ends when the board is full or nobody can move.",
]

if __name__ == "__main__":
    wanted = [int(arg) for arg in sys.argv[1:]] or range(len(PROMPTS))
    for prompt in (PROMPTS[index] for index in wanted):
        started = time.time()
        try:
            meta = forge(prompt, data_dir=DATA)
            print(f"PUBLISHED {meta['id']} attempts={len(meta['attempts'])} {time.time() - started:.0f}s", flush=True)
        except ForgeError as error:
            print(f"FAILED {prompt[:40]!r}: {error} {time.time() - started:.0f}s", flush=True)
        except Exception as error:  # keep the batch going
            print(f"ERROR {prompt[:40]!r}: {type(error).__name__} {error}", flush=True)
