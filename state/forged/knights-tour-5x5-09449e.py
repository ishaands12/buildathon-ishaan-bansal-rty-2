from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 300

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.size = 5
        self.board = [["." for _ in range(self.size)] for _ in range(self.size)]
        corners = [(0, 0), (0, self.size - 1), (self.size - 1, 0), (self.size - 1, self.size - 1)]
        self.r, self.c = self.rng.choice(corners)
        self.board[self.r][self.c] = "1"
        self.score = 1
        self.move_count = 0
        self.status = "Playing"

    def _get_knight_moves(self, r, c):
        deltas = [
            (-2, -1), (-2, 1), (-1, -2), (-1, 2),
            (1, -2), (1, 2), (2, -1), (2, 1)
        ]
        moves = []
        for dr, dc in deltas:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                if self.board[nr][nc] == ".":
                    moves.append((nr, nc))
        return moves

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": copy.deepcopy(self.board),
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def legal_moves(self):
        if self.status != "Playing":
            return []
        valid = self._get_knight_moves(self.r, self.c)
        return [f"{nr},{nc}" for nr, nc in valid]

    def apply_move(self, move):
        moves = self.legal_moves()
        if move not in moves:
            raise ValueError(f"Illegal move: {move}")
        
        nr, nc = map(int, move.split(","))
        old_score = self.score
        
        self.r, self.c = nr, nc
        self.score += 1
        self.board[nr][nc] = str(self.score)
        self.move_count += 1
        
        if not self._get_knight_moves(self.r, self.c):
            self.status = "Game Over"
            
        reward_delta = self.score - old_score
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": reward_delta
        }

    def simulate_move(self, move):
        moves = self.legal_moves()
        if move not in moves:
            raise ValueError(f"Illegal move: {move}")
        
        sim = copy.deepcopy(self)
        res = sim.apply_move(move)
        return {
            "resulting_state": res["new_state"],
            "reward_delta": res["reward_delta"]
        }

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        if state["status"] == "Game Over":
            return float(state["score"])
        
        grid = state["grid"]
        r, c = 0, 0
        for i in range(self.size):
            for j in range(self.size):
                if grid[i][j] == str(state["score"]):
                    r, c = i, j
                    
        deltas = [
            (-2, -1), (-2, 1), (-1, -2), (-1, 2),
            (1, -2), (1, 2), (2, -1), (2, 1)
        ]
        onward = 0
        for dr, dc in deltas:
            nr, nc = r + dr, c + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                if grid[nr][nc] == ".":
                    onward += 1
                    
        return float(state["score"]) - 0.1 * float(onward)
