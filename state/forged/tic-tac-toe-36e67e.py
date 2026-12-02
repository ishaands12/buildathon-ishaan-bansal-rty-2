from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 9

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.board = [""] * 9
        self.move_count = 0
        self.score = 0
        self.status = "Your turn (X)."

    def get_state(self):
        grid = [self.board[i:i+3] for i in range(0, 9, 3)]
        return {
            "game": self.game_id,
            "grid": grid,
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def _check_winner(self, b):
        wins = [
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6)
        ]
        for x, y, z in wins:
            if b[x] and b[x] == b[y] == b[z]:
                return b[x]
        if "" not in b:
            return "Draw"
        return None

    def legal_moves(self):
        if self._check_winner(self.board):
            return []
        return [str(i) for i, cell in enumerate(self.board) if cell == ""]

    def _apply_move_to_state(self, board, move):
        idx = int(move)
        if board[idx] != "":
            raise ValueError("Invalid move")
        board[idx] = "X"
        
        winner = self._check_winner(board)
        if winner:
            return winner

        empty = [i for i, c in enumerate(board) if c == ""]
        if empty:
            opp_move = self.rng.choice(empty)
            board[opp_move] = "O"
            
        return self._check_winner(board)

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        
        old_score = self.score
        board_copy = list(self.board)
        result = self._apply_move_to_state(board_copy, move)
        
        self.board = board_copy
        self.move_count += 1
        
        reward = 0
        if result == "X":
            reward = 10
            self.score += 10
            self.status = "You won!"
        elif result == "O":
            reward = -10
            self.score -= 10
            self.status = "You lost!"
        elif result == "Draw":
            self.status = "It's a draw."
        else:
            self.status = "Your turn (X)."
            
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": self.score - old_score
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        
        sim_board = list(self.board)
        sim_rng = copy.deepcopy(self.rng)
        
        idx = int(move)
        sim_board[idx] = "X"
        winner = self._check_winner(sim_board)
        if not winner:
            empty = [i for i, c in enumerate(sim_board) if c == ""]
            if empty:
                opp_move = sim_rng.choice(empty)
                sim_board[opp_move] = "O"
                winner = self._check_winner(sim_board)

        sim_score = 0
        if winner == "X":
            sim_score = 10
        elif winner == "O":
            sim_score = -10

        grid = [sim_board[i:i+3] for i in range(0, 9, 3)]
        status = "Game over." if winner else "Simulated turn."
        
        resulting_state = {
            "game": self.game_id,
            "grid": grid,
            "score": self.score + sim_score,
            "move_count": self.move_count + 1,
            "status": status
        }
        
        return {
            "resulting_state": resulting_state,
            "reward_delta": sim_score
        }

    def rank_preview(self, preview):
        return preview["reward_delta"]
