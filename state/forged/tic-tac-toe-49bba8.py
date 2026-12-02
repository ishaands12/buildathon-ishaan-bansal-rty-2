from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 9

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.grid = [["" for _ in range(3)] for _ in range(3)]
        self.move_count = 0
        self.score = 0.0
        self.status = "Your turn (X)."
        self.over = False
        self.col_map = {'a': 0, 'b': 1, 'c': 2}
        self.row_map = {'1': 0, '2': 1, '3': 2}
        self.inv_col = {0: 'a', 1: 'b', 2: 'c'}
        self.inv_row = {0: '1', 1: '2', 2: '3'}

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": copy.deepcopy(self.grid),
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def _check_winner(self, grid):
        for r in range(3):
            if grid[r][0] and grid[r][0] == grid[r][1] == grid[r][2]:
                return grid[r][0]
        for c in range(3):
            if grid[0][c] and grid[0][c] == grid[1][c] == grid[2][c]:
                return grid[0][c]
        if grid[0][0] and grid[0][0] == grid[1][1] == grid[2][2]:
            return grid[0][0]
        if grid[0][2] and grid[0][2] == grid[1][1] == grid[2][0]:
            return grid[0][2]
        
        full = all(grid[r][c] != "" for r in range(3) for c in range(3))
        if full:
            return "Draw"
        return None

    def legal_moves(self):
        if self.over:
            return []
        moves = []
        for r in range(3):
            for c in range(3):
                if self.grid[r][c] == "":
                    moves.append(f"{self.inv_col[c]}{self.inv_row[r]}")
        return moves

    def _apply_move_to_state(self, state_grid, move, player):
        c = self.col_map[move[0]]
        r = self.row_map[move[1]]
        state_grid[r][c] = player

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")

        old_score = self.score
        self._apply_move_to_state(self.grid, move, 'X')
        self.move_count += 1

        res = self._check_winner(self.grid)
        if res == 'X':
            self.score = 1.0
            self.status = "You win!"
            self.over = True
        elif res == 'Draw':
            self.score = 0.5
            self.status = "It's a draw."
            self.over = True
        else:
            opp_moves = []
            for r in range(3):
                for c in range(3):
                    if self.grid[r][c] == "":
                        opp_moves.append(f"{self.inv_col[c]}{self.inv_row[r]}")
            if opp_moves:
                opp_move = self.rng.choice(opp_moves)
                self._apply_move_to_state(self.grid, opp_move, 'O')
                self.move_count += 1
                res2 = self._check_winner(self.grid)
                if res2 == 'O':
                    self.score = 0.0
                    self.status = "Opponent wins."
                    self.over = True
                elif res2 == 'Draw':
                    self.score = 0.5
                    self.status = "It's a draw."
                    self.over = True
                else:
                    self.status = "Your turn (X)."

        reward_delta = self.score - old_score
        return {"ok": True, "new_state": self.get_state(), "reward_delta": reward_delta}

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")

        temp_game = copy.deepcopy(self)
        res = temp_game.apply_move(move)
        return {"resulting_state": res["new_state"], "reward_delta": res["reward_delta"]}

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        if state["status"] == "You win!":
            return 10.0
        elif state["status"] == "Opponent wins.":
            return -10.0
        elif state["status"] == "It's a draw.":
            return 0.0
        
        grid = state["grid"]
        score = 0.0
        if grid[1][1] == 'X':
            score += 2.0
        corners = [(0,0), (0,2), (2,0), (2,2)]
        for r, c in corners:
            if grid[r][c] == 'X':
                score += 1.0
        return score
