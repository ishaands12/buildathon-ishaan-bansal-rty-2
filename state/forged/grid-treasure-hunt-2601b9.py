from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 30

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.grid_size = 6
        self.max_steps = 30
        self.move_count = 0
        self.score = 0
        self.game_over = False
        self.player_pos = [0, 0]
        self.items = {}
        
        positions = [(r, c) for r in range(self.grid_size) for c in range(self.grid_size)]
        self.rng.shuffle(positions)
        
        self.player_pos = list(positions.pop())
        
        num_coins = self.rng.randint(6, 9)
        num_traps = self.rng.randint(4, 7)
        
        for _ in range(num_coins):
            if positions:
                r, c = positions.pop()
                self.items[(r, c)] = "coin"
                
        for _ in range(num_traps):
            if positions:
                r, c = positions.pop()
                self.items[(r, c)] = "trap"

    def get_state(self):
        grid = [["" for _ in range(self.grid_size)] for _ in range(self.grid_size)]
        for (r, c), item in self.items.items():
            if item == "coin":
                grid[r][c] = "C"
            elif item == "trap":
                grid[r][c] = "T"
        pr, pc = self.player_pos
        grid[pr][pc] = "P"

        status = "Game over." if self.game_over else "In progress."
        return {
            "game": self.game_id,
            "grid": grid,
            "score": self.score,
            "move_count": self.move_count,
            "status": status
        }

    def legal_moves(self):
        if self.game_over or self.move_count >= self.max_steps or not any(v == "coin" for v in self.items.values()):
            return []
        
        moves = []
        r, c = self.player_pos
        if r > 0:
            moves.append("up")
        if r < self.grid_size - 1:
            moves.append("down")
        if c > 0:
            moves.append("left")
        if c < self.grid_size - 1:
            moves.append("right")
        return moves

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Invalid move: {move}")
        
        sim = copy.deepcopy(self)
        sim._execute_move(move)
        
        old_score = self.score
        self.player_pos = sim.player_pos
        self.move_count = sim.move_count
        self.score = sim.score
        self.items = sim.items
        self.game_over = sim.game_over
        
        reward_delta = self.score - old_score
        return {
            "ok": True,
            "new_state": self.get_state(),
            "reward_delta": reward_delta
        }

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError(f"Invalid move: {move}")
        
        sim = copy.deepcopy(self)
        old_score = sim.score
        sim._execute_move(move)
        reward_delta = sim.score - old_score
        return {
            "resulting_state": sim.get_state(),
            "reward_delta": reward_delta
        }

    _deltas = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}

    def _execute_move(self, move):
        dr, dc = self._deltas[move]
        self.player_pos[0] += dr
        self.player_pos[1] += dc
        self.move_count += 1
        
        pos_tuple = tuple(self.player_pos)
        if pos_tuple in self.items:
            item = self.items.pop(pos_tuple)
            if item == "coin":
                self.score += 10
            elif item == "trap":
                self.score -= 5
                
        if self.move_count >= self.max_steps or not any(v == "coin" for v in self.items.values()):
            self.game_over = True

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        score = state["score"]
        grid = state["grid"]
        pr, pc = 0, 0
        coins_left = 0
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if grid[r][c] == "P":
                    pr, pc = r, c
                elif grid[r][c] == "C":
                    coins_left += 1

        min_dist = 999
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if grid[r][c] == "C":
                    dist = abs(r - pr) + abs(c - pc)
                    if dist < min_dist:
                        min_dist = dist

        return score * 10 - min_dist - coins_left * 5
