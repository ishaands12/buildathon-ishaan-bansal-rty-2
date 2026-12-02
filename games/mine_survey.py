from random import Random

from games.base import GameInterface

SIZE = 5
CELLS = [(r, c) for r in range(SIZE) for c in range(SIZE)]


def neighbors(cell):
    row, col = cell
    return {other for other in CELLS if other != cell
            and max(abs(other[0]-row), abs(other[1]-col)) == 1}


class MineSurvey(GameInterface):
    game_id = "mine-survey"
    step_budget = 25

    def __init__(self, seed=0):
        self.mines = set(Random(seed).sample(CELLS[1:], 4))
        self.revealed = {CELLS[0]}
        self.lost = False
        self.move_count = 0

    def get_state(self):
        grid = [[len(neighbors((r,c)) & self.mines) if (r,c) in self.revealed else None
                 for c in range(SIZE)] for r in range(SIZE)]
        return dict(game=self.game_id, grid=grid, score=len(self.revealed)-1,
                    move_count=self.move_count, lost=self.lost, won=len(self.revealed)==21)

    def legal_moves(self):
        if self.lost or len(self.revealed)==21:
            return []
        return [f"{r},{c}" for r,c in CELLS if (r,c) not in self.revealed]

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose an unrevealed cell.")
        cell = tuple(map(int, move.split(",")))
        self.move_count += 1
        self.lost = cell in self.mines
        if not self.lost:
            self.revealed.add(cell)
        return dict(ok=True, new_state=self.get_state(), reward_delta=int(not self.lost))

    def simulate_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose an unrevealed cell.")
        grid = self.get_state()["grid"]
        cell = tuple(map(int, move.split(",")))
        informed = []
        for clue in neighbors(cell) & self.revealed:
            unknown = neighbors(clue) - self.revealed
            informed.append(grid[clue[0]][clue[1]] / len(unknown))
        risk = min(informed) if informed else 4 / (25-len(self.revealed))
        return dict(resulting_state={"estimated_risk": risk}, reward_delta=0)

    def rank_preview(self, preview):
        return -preview["resulting_state"]["estimated_risk"]
