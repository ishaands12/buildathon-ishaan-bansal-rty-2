from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 36

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.board = [["" for _ in range(6)] for _ in range(6)]
        self.score = 0
        self.move_count = 0
        self.game_status = "Place a queen on a safe square."

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": copy.deepcopy(self.board),
            "score": self.score,
            "move_count": self.move_count,
            "status": self.game_status
        }

    def _is_safe(self, board, r, c):
        if board[r][c] != "":
            return False
        for i in range(6):
            for j in range(6):
                if board[i][j] == "Q":
                    if i == r or j == c or abs(i - r) == abs(j - c):
                        return False
        return True

    def legal_moves(self):
        if self.score >= 6 or self.move_count >= self.step_budget:
            return []
        moves = []
        for r in range(6):
            for c in range(6):
                if self._is_safe(self.board, r, c):
                    moves.append(f"{r},{c}")
        if not moves:
            return []
        return moves

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        r, c = map(int, move.split(","))
        old_score = self.score
        self.board[r][c] = "Q"
        self.score += 1
        self.move_count += 1
        
        if self.score == 6:
            self.game_status = "Victory! All 6 queens placed."
        elif not self.legal_moves():
            self.game_status = "Game over. No safe squares left."
        else:
            self.game_status = f"Placed queen at ({r},{c})."
            
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": self.score - old_score
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        r, c = map(int, move.split(","))
        sim_board = copy.deepcopy(self.board)
        sim_board[r][c] = "Q"
        sim_score = self.score + 1
        sim_move_count = self.move_count + 1
        
        sim_safe_count = 0
        for i in range(6):
            for j in range(6):
                if sim_board[i][j] == "":
                    safe = True
                    for x in range(6):
                        for y in range(6):
                            if sim_board[x][y] == "Q":
                                if x == i or y == j or abs(x - i) == abs(y - j):
                                    safe = False
                    if safe:
                        sim_safe_count += 1

        if sim_score == 6:
            sim_status = "Victory! All 6 queens placed."
        elif sim_safe_count == 0:
            sim_status = "Game over. No safe squares left."
        else:
            sim_status = f"Placed queen at ({r},{c})."

        resulting_state = {
            "game": self.game_id,
            "grid": sim_board,
            "score": sim_score,
            "move_count": sim_move_count,
            "status": sim_status
        }
        return {
            "resulting_state": resulting_state,
            "reward_delta": 1
        }

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        grid = state["grid"]
        safe_count = 0
        for i in range(6):
            for j in range(6):
                if grid[i][j] == "":
                    safe = True
                    for x in range(6):
                        for y in range(6):
                            if grid[x][y] == "Q":
                                if x == i or y == j or abs(x - i) == abs(y - j):
                                    safe = False
                    if safe:
                        safe_count += 1
        return state["score"] * 10.0 + safe_count
