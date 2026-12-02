"""Original Python implementation of the 2048 game rules."""

import random

from games.base import GameInterface

DIRECTIONS = ("left", "down", "right", "up")


def collapse(line):
    tiles = [value for value in line if value]
    merged, reward = [], 0
    while tiles:
        value = tiles.pop(0)
        if tiles and tiles[0] == value:
            tiles.pop(0)
            value *= 2
            reward += value
        merged.append(value)
    return merged + [0] * (len(line) - len(merged)), reward


def slide(board, move):
    columns = move in ("up", "down")
    reverse = move in ("right", "down")
    lines = [list(line) for line in (zip(*board) if columns else board)]
    reward = 0
    for index, line in enumerate(lines):
        result, gain = collapse(line[::-1] if reverse else line)
        lines[index] = result[::-1] if reverse else result
        reward += gain
    return ([list(line) for line in zip(*lines)] if columns else lines), reward


class Game2048(GameInterface):
    game_id = "2048"
    step_budget = 600

    def __init__(self, seed: int = 0):
        self.random = random.Random(seed)
        self.board = [[0] * 4 for _ in range(4)]
        self.score = self.move_count = 0
        self._spawn()
        self._spawn()

    def _spawn(self):
        free = [(r, c) for r, row in enumerate(self.board) for c, value in enumerate(row) if not value]
        row, column = self.random.choice(free)
        self.board[row][column] = 4 if self.random.random() < 0.1 else 2

    def get_state(self):
        return {
            "game": self.game_id, "board": [row[:] for row in self.board],
            "score": self.score, "move_count": self.move_count,
        }

    def legal_moves(self):
        return [move for move in DIRECTIONS if slide(self.board, move)[0] != self.board]

    def _valid(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose a move returned by legal_moves.")

    def apply_move(self, move):
        self._valid(move)
        self.board, reward = slide(self.board, move)
        self._spawn()
        self.score += reward
        self.move_count += 1
        return {"ok": True, "new_state": self.get_state(), "reward_delta": reward}

    def simulate_move(self, move):
        self._valid(move)
        board, reward = slide(self.board, move)
        return {
            "resulting_state": {**self.get_state(), "board": board, "score": self.score + reward},
            "reward_delta": reward,
        }

    def requires_simulation(self, move):
        after, _ = slide(self.board, move)
        highest = max(map(max, self.board))
        return any(
            value == highest and after[r][c] != highest
            for r, row in enumerate(self.board) for c, value in enumerate(row)
        )

    def verify_result(self, before, move, expected, result):
        mismatch = super().verify_result(before, move, expected, result)
        if mismatch:
            return mismatch
        slid, reward = slide(before["board"], move)
        after = result["new_state"]
        spawned = [(a, b) for left, right in zip(slid, after["board"])
                   for a, b in zip(left, right) if a != b]
        if spawned not in ([(0, 2)], [(0, 4)]) or result["reward_delta"] != reward:
            return "Expected exactly one spawn and a score delta matching the merges."
        return None

    def preview_features(self, preview):
        """Heuristic terms of a preview. rank_preview is their fixed starting mix."""
        board = preview["resulting_state"]["board"]
        peak = max(map(max, board))
        corners = (board[0][0], board[0][-1], board[-1][0], board[-1][-1])
        log_levels = [[value.bit_length() - 1 if value else 0 for value in row] for row in board]
        axes = log_levels + [list(column) for column in zip(*log_levels)]
        disorder = sum(
            min(sum(max(0, a - b) for a, b in zip(line, line[1:])),
                sum(max(0, b - a) for a, b in zip(line, line[1:])))
            for line in axes
        )
        neighbours = [(a, b) for line in axes for a, b in zip(line, line[1:]) if a and b]
        return {
            "blanks": sum(not value for row in board for value in row),
            "corner": peak.bit_length() * (peak in corners),
            "disorder": disorder,
            "pairs": sum(a == b for a, b in neighbours),
            "rough": sum(abs(a - b) for a, b in neighbours),
            "gain": preview["reward_delta"] ** 0.5,
        }

    def rank_preview(self, preview):
        terms = self.preview_features(preview)
        return 14 * terms["blanks"] + 3 * terms["corner"] - 5 * terms["disorder"] + terms["gain"]

    def stalled(self, before, after):
        return before["score"] == after["score"]
