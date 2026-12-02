from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 100

    def __init__(self, seed=0):
        self.game_id = "five_by_five_connect_four"
        self.rng = random.Random(seed)
        self.rows = 5
        self.cols = 5
        self.grid = [["" for _ in range(self.cols)] for _ in range(self.rows)]
        self.score = 0
        self.move_count = 0
        self.status = "Your turn."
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
                moves.append(str(c))
        return moves

    def _drop_piece(self, grid, col, piece):
        r = -1
        for row in range(self.rows - 1, -1, -1):
            if grid[row][col] == "":
                r = row
                break
        if r != -1:
            grid[r][col] = piece
        return r

    def _check_win(self, grid, piece):
        for r in range(self.rows):
            for c in range(self.cols):
                if c + 3 < self.cols and all(grid[r][c+i] == piece for i in range(4)):
                    return True
                if r + 3 < self.rows and all(grid[r+i][c] == piece for i in range(4)):
                    return True
                if r + 3 < self.rows and c + 3 < self.cols and all(grid[r+i][c+i] == piece for i in range(4)):
                    return True
                if r + 3 < self.rows and c - 3 >= 0 and all(grid[r+i][c-i] == piece for i in range(4)):
                    return True
        return False

    def _is_full(self, grid):
        return all(grid[0][c] != "" for c in range(self.cols))

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Invalid move")
        
        old_score = self.score
        col = int(move)
        
        self._drop_piece(self.grid, col, "X")
        self.move_count += 1
        
        if self._check_win(self.grid, "X"):
            self.score += 10
            self.status = "You win!"
            self.game_over = True
        elif self._is_full(self.grid):
            self.status = "Draw."
            self.game_over = True
        else:
            opp_cols = [str(c) for c in range(self.cols) if self.grid[0][c] == ""]
            if opp_cols:
                opp_move = self.rng.choice(opp_cols)
                self._drop_piece(self.grid, int(opp_move), "O")
                self.move_count += 1
                if self._check_win(self.grid, "O"):
                    self.score -= 10
                    self.status = "Opponent wins!"
                    self.game_over = True
                elif self._is_full(self.grid):
                    self.status = "Draw."
                    self.game_over = True

        reward_delta = self.score - old_score
        return {"ok": True, "new_state": self.get_state(), "reward_delta": reward_delta}

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Invalid move")
        
        temp_game = copy.deepcopy(self)
        res = temp_game.apply_move(move)
        return {"resulting_state": res["new_state"], "reward_delta": res["reward_delta"]}

    def rank_preview(self, preview):
        st = preview["resulting_state"]
        if st["status"] == "You win!":
            return 100.0
        if st["status"] == "Opponent wins!":
            return -100.0
        return float(preview["reward_delta"])
