from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 20

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.grid_size = 8
        self.max_steps = 20
        self.move_count = 0
        self.score = 0
        self.game_over = False
        self.player_pos = [0, 0]
        self.items = {}
        
        positions = [(r, c) for r in range(self.grid_size) for c in range(self.grid_size)]
        self.rng.shuffle(positions)
        
        self.player_pos = list(positions.pop())
        
        num_beacons = self.rng.randint(5, 7)
        num_surges = self.rng.randint(6, 9)
        
        for _ in range(num_beacons):
            if positions:
                r, c = positions.pop()
                self.items[(r, c)] = "beacon"
                
        for _ in range(num_surges):
            if positions:
                r, c = positions.pop()
                self.items[(r, c)] = "surge"

    def get_state(self):
        grid = [["" for _ in range(self.grid_size)] for _ in range(self.grid_size)]
        for (r, c), item in self.items.items():
            if item == "beacon":
                grid[r][c] = "B"
            elif item == "surge":
                grid[r][c] = "S"
        pr, pc = self.player_pos
        grid[pr][pc] = "P"

        beacons_left = sum(1 for v in self.items.values() if v == "beacon")
        if self.game_over:
            if self.score >= 120:
                status = "The storm clears entirely; the great beacon shines eternally, saving countless ships!"
            else:
                status = "The storm overpowers the coast; the light flickers out in the dark night."
        else:
            if self.move_count == 0:
                status = "Dark clouds gather over the jagged coastline as the fierce storm begins."
            elif self.move_count < 5:
                status = "Waves crash hard against the cliffs while you race to secure the lantern."
            elif self.move_count < 10:
                status = "Gale-force winds howl through the tower stairs; danger surrounds every turn."
            elif self.move_count < 15:
                status = "The sea swells violently, threatening to engulf the lower stone foundations."
            else:
                status = "The final tempest strikes; only bold leaps can rescue the fading light now."

        return {
            "game": self.game_id,
            "grid": grid,
            "score": self.score,
            "move_count": self.move_count,
            "status": status
        }

    def legal_moves(self):
        if self.game_over or self.move_count >= self.max_steps or not any(v == "beacon" for v in self.items.values()):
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
            
        if r > 1:
            moves.append("leap_up")
        if r < self.grid_size - 2:
            moves.append("leap_down")
        if c > 1:
            moves.append("leap_left")
        if c < self.grid_size - 2:
            moves.append("leap_right")
            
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

    _deltas = {
        "up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1),
        "leap_up": (-2, 0), "leap_down": (2, 0), "leap_left": (0, -2), "leap_right": (0, 2)
    }

    def _execute_move(self, move):
        dr, dc = self._deltas[move]
        self.player_pos[0] += dr
        self.player_pos[1] += dc
        self.move_count += 1
        
        pos_tuple = tuple(self.player_pos)
        is_leap = move.startswith("leap")
        
        if pos_tuple in self.items:
            item = self.items.pop(pos_tuple)
            if item == "beacon":
                self.score += 35 if is_leap else 15
            elif item == "surge":
                self.score -= 25 if is_leap else 10
                
        if self.move_count >= self.max_steps or not any(v == "beacon" for v in self.items.values()):
            self.game_over = True

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        score = state["score"]
        grid = state["grid"]
        pr, pc = 0, 0
        beacons_left = 0
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if grid[r][c] == "P":
                    pr, pc = r, c
                elif grid[r][c] == "B":
                    beacons_left += 1

        min_dist = 999
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if grid[r][c] == "B":
                    dist = abs(r - pr) + abs(c - pc)
                    if dist < min_dist:
                        min_dist = dist

        return score * 15 - min_dist - beacons_left * 8
