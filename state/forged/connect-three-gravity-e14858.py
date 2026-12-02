from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 16

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.game_id = "connect_three_gravity"
        self.rows = 4
        self.cols = 4
        self.grid = [["" for _ in range(self.cols)] for _ in range(self.rows)]
        self.score = 0
        self.move_count = 0
        self.status = "Your turn (X). Choose column 1-4."
        self.game_over = False

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": copy.deepcopy(self.grid),
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def legal_moves(self):
        if self.game_over:
            return []
        moves = []
        for c in range(self.cols):
            if self.grid[0][c] == "":
                moves.append(str(c + 1))
        return moves

    def _drop_piece(self, grid, col, symbol):
        r = -1
        for row in range(self.rows - 1, -1, -1):
            if grid[row][col] == "":
                r = row
                break
        if r != -1:
            grid[r][col] = symbol
        return r

    def _check_win(self, grid, symbol):
        for r in range(self.rows):
            for c in range(self.cols):
                if c + 2 < self.cols and grid[r][c] == symbol and grid[r][c+1] == symbol and grid[r][c+2] == symbol:
                    return True
                if r + 2 < self.rows and grid[r][c] == symbol and grid[r+1][c] == symbol and grid[r+2][c] == symbol:
                    return True
                if r + 2 < self.rows and c + 2 < self.cols and grid[r][c] == symbol and grid[r+1][c+1] == symbol and grid[r+2][c+2] == symbol:
                    return True
                if r + 2 < self.rows and c - 2 >= 0 and grid[r][c] == symbol and grid[r+1][c-1] == symbol and grid[r+2][c-2] == symbol:
                    return True
        return False

    def _is_full(self, grid):
        return all(grid[0][c] != "" for c in range(self.cols))

    def _execute_move(self, move):
        c = int(move) - 1
        old_score = self.score
        
        self._drop_piece(self.grid, c, "X")
        self.move_count += 1

        if self._check_win(self.grid, "X"):
            self.score += 10
            self.game_over = True
            self.status = "You win!"
            return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

        if self._is_full(self.grid):
            self.game_over = True
            self.status = "Draw!"
            return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

        opp_cols = [col for col in range(self.cols) if self.grid[0][col] == ""]
        if opp_cols:
            opp_col = self.rng.choice(opp_cols)
            self._drop_piece(self.grid, opp_col, "O")
            self.move_count += 1

            if self._check_win(self.grid, "O"):
                self.score -= 5
                self.game_over = True
                self.status = "Opponent wins!"
                return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

            if self._is_full(self.grid):
                self.game_over = True
                self.status = "Draw!"
                return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

        self.status = "Your turn (X). Choose column 1-4."
        return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        return self._execute_move(move)

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        sim = copy.deepcopy(self)
        res = sim._execute_move(move)
        return {"resulting_state": res["new_state"], "reward_delta": res["reward_delta"]}

    def rank_preview(self, preview):
        st = preview["resulting_state"]
        if st["status"] == "You win!":
            return 100.0
        if st["status"] == "Opponent wins!":
            return -100.0
        return float(preview["reward_delta"])
