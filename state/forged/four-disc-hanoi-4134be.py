from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 60

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.game_id = ""
        self.pegs = {'A': [4, 3, 2, 1], 'B': [], 'C': []}
        self.move_count = 0
        self.score = 0
        self.status = "In progress"

    def get_state(self):
        grid = []
        for i in range(4):
            row = []
            for p in ['A', 'B', 'C']:
                stack = self.pegs[p]
                if len(stack) > (3 - i):
                    row.append(str(stack[3 - i]))
                else:
                    row.append("")
            grid.append(row)
        return {
            "game": self.game_id,
            "grid": grid,
            "score": self.score,
            "move_count": self.move_count,
            "status": self.status
        }

    def legal_moves(self):
        if self.status != "In progress" or self.move_count >= self.step_budget:
            return []
        moves = []
        pegs = ['A', 'B', 'C']
        for src in pegs:
            if not self.pegs[src]:
                continue
            top_disc = self.pegs[src][-1]
            for dst in pegs:
                if src == dst:
                    continue
                dst_stack = self.pegs[dst]
                if not dst_stack or dst_stack[-1] > top_disc:
                    moves.append(f"{src}>{dst}")
        return moves

    def _apply(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        src, dst = move.split('>')
        disc = self.pegs[src].pop()
        self.pegs[dst].append(disc)
        self.move_count += 1
        old_score = self.score
        self.score = len(self.pegs['C'])
        reward_delta = self.score - old_score

        if len(self.pegs['C']) == 4:
            self.status = "Won"
        elif self.move_count >= self.step_budget:
            self.status = "Game over"
        return reward_delta

    def apply_move(self, move):
        reward_delta = self._apply(move)
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": reward_delta
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Illegal move: {move}")
        cloned = copy.deepcopy(self)
        reward_delta = cloned._apply(move)
        return {
            "resulting_state": cloned.get_state(),
            "reward_delta": reward_delta
        }

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        score = state["score"]
        c_stack = 0
        for row in state["grid"]:
            if row[2] != "":
                c_stack += 1
        return float(score * 10 + c_stack)
