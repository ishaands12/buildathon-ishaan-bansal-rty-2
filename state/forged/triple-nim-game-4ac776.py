from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 60

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.game_id = "nim"
        self.piles = [3, 5, 7]
        self.score = 0
        self.move_count = 0
        self.status = "Your turn. Choose a pile and number of stones."

    def get_state(self) -> dict:
        return {
            "game": self.game_id,
            "grid": [[str(p)] for p in self.piles],
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def legal_moves(self) -> list[str]:
        if sum(self.piles) == 0:
            return []
        moves = []
        for i, count in enumerate(self.piles):
            for n in range(1, count + 1):
                moves.append(f"{i} {n}")
        return moves

    def _execute_move(self, move: str):
        parts = move.split()
        if len(parts) != 2:
            raise ValueError("Invalid move format")
        i, n = int(parts[0]), int(parts[1])
        if i < 0 or i >= len(self.piles) or n < 1 or n > self.piles[i]:
            raise ValueError("Illegal move")
        self.piles[i] -= n
        self.move_count += 1

    def apply_move(self, move: str) -> dict:
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        old_score = self.score
        self._execute_move(move)
        
        if sum(self.piles) == 0:
            self.score += 100
            self.status = "You won by taking the last stone!"
            return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

        opp_moves = self.legal_moves()
        if opp_moves:
            opp_move = self.rng.choice(opp_moves)
            self._execute_move(opp_move)
            if sum(self.piles) == 0:
                self.score -= 100
                self.status = "Opponent took the last stone. You lost."
                return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

        self.status = "Your turn."
        return {"ok": True, "new_state": self.get_state(), "reward_delta": self.score - old_score}

    def simulate_move(self, move: str) -> dict:
        if move not in self.legal_moves():
            raise ValueError("Illegal move")
        sim_game = copy.deepcopy(self)
        old_score = sim_game.score
        sim_game._execute_move(move)
        
        if sum(sim_game.piles) == 0:
            sim_game.score += 100
            sim_game.status = "Simulated win."
            return {"resulting_state": sim_game.get_state(), "reward_delta": sim_game.score - old_score}

        opp_moves = sim_game.legal_moves()
        if opp_moves:
            opp_move = sim_game.rng.choice(opp_moves)
            sim_game._execute_move(opp_move)
            if sum(sim_game.piles) == 0:
                sim_game.score -= 100
                sim_game.status = "Simulated loss."

        return {"resulting_state": sim_game.get_state(), "reward_delta": sim_game.score - old_score}

    def rank_preview(self, preview: dict) -> float:
        state = preview["resulting_state"]
        flat_piles = [int(row[0]) for row in state["grid"]]
        nim_sum = flat_piles[0] ^ flat_piles[1] ^ flat_piles[2]
        score = state["score"]
        if score > 0:
            return 1000.0
        if score < 0:
            return -1000.0
        return float(score) - float(nim_sum) - 0.1 * sum(flat_piles)
