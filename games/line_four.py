from copy import deepcopy

from games.base import GameInterface


def aligned(board, token):
    return any(
        all(0 <= r+i*dr < 6 and 0 <= c+i*dc < 7 and board[r+i*dr][c+i*dc] == token
            for i in range(4))
        for r in range(6) for c in range(7)
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1))
        if board[r][c] == token
    )


class LineFour(GameInterface):
    game_id = "line-four"
    step_budget = 48

    def __init__(self, seed=0):
        self.board = [[0]*7 for _ in range(6)]
        self.side = seed % 2 + 1
        self.winner = self.move_count = 0

    def get_state(self):
        return dict(game=self.game_id, grid=self.board_copy(), player=self.side,
                    winner=self.winner, score=int(bool(self.winner)),
                    move_count=self.move_count)

    def board_copy(self):
        return [row[:] for row in self.board]

    def legal_moves(self):
        return [] if self.winner else [str(c+1) for c in range(7) if not self.board[0][c]]

    def apply_move(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose an open column.")
        c = int(move)-1
        r = next(r for r in range(5, -1, -1) if not self.board[r][c])
        self.board[r][c] = self.side
        self.winner = self.side if aligned(self.board, self.side) else 0
        self.side = 3-self.side
        self.move_count += 1
        return dict(ok=True, new_state=self.get_state(), reward_delta=int(bool(self.winner)))

    def simulate_move(self, move):
        copy = deepcopy(self)
        result = copy.apply_move(move)
        replies = 0
        for reply in copy.legal_moves():
            position = deepcopy(copy)
            replies += position.apply_move(reply)["reward_delta"]
        return dict(resulting_state=result["new_state"], reward_delta=result["reward_delta"],
                    opposing_wins=replies, column=int(move))

    def rank_preview(self, preview):
        return 100*preview["reward_delta"] - 20*preview["opposing_wins"] - abs(preview["column"]-4)
