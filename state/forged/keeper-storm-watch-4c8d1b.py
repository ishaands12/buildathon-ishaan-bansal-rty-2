import random
from games.base import GameInterface

DIRECTIONS = ("left", "down", "right", "up", "surge")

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
    if move == "surge":
        new_board = [row[:] for row in board]
        flat = [(r, c, val) for r, row in enumerate(new_board) for c, val in enumerate(row) if val > 0]
        if not flat:
            return new_board, 0
        flat.sort(key=lambda x: x[2])
        r, c, _ = flat[0]
        new_board[r][c] = 0
        return new_board, 0
    columns = move in ("up", "down")
    reverse = move in ("right", "down")
    lines = [list(line) for line in (zip(*board) if columns else board)]
    reward = 0
    for index, line in enumerate(lines):
        result, gain = collapse(line[::-1] if reverse else line)
        lines[index] = result[::-1] if reverse else result
        reward += gain
    return ([list(line) for line in zip(*lines)] if columns else lines), reward

class Game(GameInterface):
    step_budget = 300

    def __init__(self, seed: int = 0):
        self.random = random.Random(seed)
        self._game_id = "keeper_storm_watch"
        self.grid = [[0] * 4 for _ in range(4)]
        self.score = 0
        self.move_count = 0
        self._spawn()
        self._spawn()

    def _spawn(self):
        free = [(r, c) for r, row in enumerate(self.grid) for c, value in enumerate(row) if not value]
        if not free:
            return
        row, column = self.random.choice(free)
        self.grid[row][column] = 4 if self.random.random() < 0.1 else 2

    def get_state(self):
        if self.score < 50:
            status = "The gale begins to howl against the reinforced glass of the tower."
        elif self.score < 150:
            status = "Heavy rain lashes the beacon as generator cells flicker and overload."
        elif self.score < 300:
            status = "Lightning strikes near the coast; the lighthouse battery strains heavily."
        elif self.score < 600:
            status = "The peak of the tempest tests every circuit; survival hangs in the balance."
        else:
            status = "The storm breaks as the blinding beacon pierces the night successfully!"
        return {
            "game": self._game_id,
            "grid": [[str(v) if v else "" for v in row] for row in self.grid],
            "score": self.score,
            "move_count": self.move_count,
            "status": status,
        }

    def legal_moves(self):
        if not any(0 in row for row in self.grid) and not self._has_merges():
            return []
        moves = []
        for move in DIRECTIONS:
            if move == "surge":
                if any(v > 0 for row in self.grid for v in row):
                    moves.append(move)
            else:
                new_board, _ = slide(self.grid, move)
                if new_board != self.grid:
                    moves.append(move)
        return moves

    def _has_merges(self):
        for r in range(4):
            for c in range(4):
                val = self.grid[r][c]
                if val == 0:
                    return True
                if r < 3 and self.grid[r+1][c] == val:
                    return True
                if c < 3 and self.grid[r][c+1] == val:
                    return True
        return False

    def _valid(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose a move returned by legal_moves.")

    def apply_move(self, move):
        self._valid(move)
        new_board, reward = slide(self.grid, move)
        self.grid = new_board
        if move != "surge":
            self._spawn()
        self.score += reward
        self.move_count += 1
        return {"ok": True, "new_state": self.get_state(), "reward_delta": reward}

    def simulate_move(self, move):
        self._valid(move)
        board, reward = slide(self.grid, move)
        sim_grid = [row[:] for row in board]
        if move != "surge":
            free = [(r, c) for r, row in enumerate(sim_grid) for c, value in enumerate(row) if not value]
            if free:
                row, column = free[0]
                sim_grid[row][column] = 2
        dummy = Game(0)
        dummy.grid = sim_grid
        dummy.score = self.score + reward
        dummy.move_count = self.move_count + 1
        return {
            "resulting_state": dummy.get_state(),
            "reward_delta": reward,
        }

    def rank_preview(self, preview):
        board_vals = [[int(v) if v else 0 for v in row] for row in preview["resulting_state"]["grid"]]
        blanks = sum(1 for row in board_vals for v in row if v == 0)
        peak = max(max(row) for row in board_vals) if board_vals else 0
        corners = [board_vals[0][0], board_vals[0][3], board_vals[3][0], board_vals[3][3]]
        corner_bonus = peak * 2 if peak in corners else 0
        return blanks * 10 + corner_bonus + preview["reward_delta"]
