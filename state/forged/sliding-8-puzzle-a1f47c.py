from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 60

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.grid = [[1, 2, 3], [4, 5, 6], [7, 8, 0]]
        self.move_count = 0
        self._shuffle()

    def _find_blank(self, grid):
        for r in range(3):
            for c in range(3):
                if grid[r][c] == 0:
                    return r, c
        return 0, 0

    def _shuffle(self):
        moves = ['up', 'down', 'left', 'right']
        for _ in range(100):
            br, bc = self._find_blank(self.grid)
            valid = []
            if br > 0: valid.append('up')
            if br < 2: valid.append('down')
            if bc > 0: valid.append('left')
            if bc < 2: valid.append('right')
            m = self.rng.choice(valid)
            nr, nc = br, bc
            if m == 'up': nr = br - 1
            elif m == 'down': nr = br + 1
            elif m == 'left': nc = bc - 1
            elif m == 'right': nc = bc + 1
            self.grid[br][bc], self.grid[nr][nc] = self.grid[nr][nc], self.grid[br][bc]
        self.move_count = 0

    def _home_score(self, grid):
        score = 0
        target = {
            1: (0, 0), 2: (0, 1), 3: (0, 2),
            4: (1, 0), 5: (1, 1), 6: (1, 2),
            7: (2, 0), 8: (2, 1), 0: (2, 2)
        }
        for r in range(3):
            for c in range(3):
                val = grid[r][c]
                if target[val] == (r, c):
                    score += 1
        return score

    def get_state(self):
        g = [[str(cell) if cell != 0 else "" for cell in row] for row in self.grid]
        status = "Game over." if self.move_count >= self.step_budget else "Game in progress."
        return {
            "game": self.game_id,
            "grid": g,
            "score": self._home_score(self.grid),
            "move_count": self.move_count,
            "status": status
        }

    def legal_moves(self):
        if self.move_count >= self.step_budget:
            return []
        br, bc = self._find_blank(self.grid)
        moves = []
        if br > 0: moves.append('up')
        if br < 2: moves.append('down')
        if bc > 0: moves.append('left')
        if bc < 2: moves.append('right')
        return moves

    def _apply_move_to_grid(self, grid, move):
        br, bc = self._find_blank(grid)
        nr, nc = br, bc
        if move == 'up': nr = br - 1
        elif move == 'down': nr = br + 1
        elif move == 'left': nc = bc - 1
        elif move == 'right': nc = bc + 1
        new_grid = copy.deepcopy(grid)
        new_grid[br][bc], new_grid[nr][nc] = new_grid[nr][nc], new_grid[br][bc]
        return new_grid

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        old_score = self._home_score(self.grid)
        self.grid = self._apply_move_to_grid(self.grid, move)
        self.move_count += 1
        new_score = self._home_score(self.grid)
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": new_score - old_score
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        old_score = self._home_score(self.grid)
        sim_grid = self._apply_move_to_grid(self.grid, move)
        new_score = self._home_score(sim_grid)
        g = [[str(cell) if cell != 0 else "" for cell in row] for row in sim_grid]
        status = "Game over." if self.move_count + 1 >= self.step_budget else "Game in progress."
        sim_state = {
            "game": self.game_id,
            "grid": g,
            "score": new_score,
            "move_count": self.move_count + 1,
            "status": status
        }
        return {
            "resulting_state": sim_state,
            "reward_delta": new_score - old_score
        }

    def rank_preview(self, preview):
        return preview["reward_delta"]
