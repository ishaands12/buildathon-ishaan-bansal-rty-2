from games.base import GameInterface
import random
import copy

class Game(GameInterface):
    step_budget = 100

    def __init__(self, seed=0):
        self.rng = random.Random(seed)
        self.board = [["" for _ in range(6)] for _ in range(6)]
        self.board[2][2] = "W"
        self.board[2][3] = "B"
        self.board[3][2] = "B"
        self.board[3][3] = "W"
        self.current_player = "B"
        self.score_b = 2
        self.score_w = 2
        self.move_count = 0
        self.status = "Black's turn."
        self.over = False

    def get_state(self):
        return {
            "game": self.game_id,
            "grid": copy.deepcopy(self.board),
            "score": self.score_b,
            "move_count": self.move_count,
            "status": self.status
        }

    def _get_flips(self, board, r, c, player):
        if board[r][c] != "":
            return []
        opponent = "W" if player == "B" else "B"
        directions = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
        flips = []
        for dr, dc in directions:
            curr_r, curr_r_path = r + dr, []
            curr_c = c + dc
            while 0 <= curr_r < 6 and 0 <= curr_c < 6 and board[curr_r][curr_c] == opponent:
                curr_r_path.append((curr_r, curr_c))
                curr_r += dr
                curr_c += dc
            if curr_r_path and 0 <= curr_r < 6 and 0 <= curr_c < 6 and board[curr_r][curr_c] == player:
                flips.extend(curr_r_path)
        return flips

    def _get_player_moves(self, board, player):
        moves = []
        for r in range(6):
            for c in range(6):
                if self._get_flips(board, r, c, player):
                    moves.append(f"{r},{c}")
        return moves

    def legal_moves(self):
        if self.over:
            return []
        moves = self._get_player_moves(self.board, "B")
        if not moves:
            return ["pass"]
        return moves

    def _apply_move_internal(self, board, move, player):
        new_board = copy.deepcopy(board)
        if move == "pass":
            return new_board
        r, c = map(int, move.split(","))
        flips = self._get_flips(new_board, r, c, player)
        new_board[r][c] = player
        for fr, fc in flips:
            new_board[fr][fc] = player
        return new_board

    def _update_scores(self, board):
        b_count = sum(row.count("B") for row in board)
        w_count = sum(row.count("W") for row in board)
        return b_count, w_count

    def apply_move(self, move):
        legals = self.legal_moves()
        if move not in legals:
            raise ValueError(f"Illegal move: {move}")

        old_score = self.score_b
        self.board = self._apply_move_internal(self.board, move, "B")
        self.move_count += 1

        w_moves = self._get_player_moves(self.board, "W")
        if w_moves:
            w_move = self.rng.choice(w_moves)
            self.board = self._apply_move_internal(self.board, w_move, "W")

        self.score_b, self.score_w = self._update_scores(self.board)
        
        b_moves = self._get_player_moves(self.board, "B")
        w_moves_after = self._get_player_moves(self.board, "W")
        board_full = all(cell != "" for row in self.board for cell in row)

        if board_full or (not b_moves and not w_moves_after):
            self.over = True
            if self.score_b > self.score_w:
                self.status = f"Game over. Black wins {self.score_b}-{self.score_w}!"
            elif self.score_w > self.score_b:
                self.status = f"Game over. White wins {self.score_w}-{self.score_b}!"
            else:
                self.status = f"Game over. Draw {self.score_b}-{self.score_w}!"
        else:
            self.status = "Black's turn."

        reward_delta = self.score_b - old_score
        return {"ok": True, "new_state": self.get_state(), "reward_delta": reward_delta}

    def simulate_move(self, move):
        legals = self.legal_moves()
        if move not in legals:
            raise ValueError(f"Illegal move: {move}")
        sim_game = copy.deepcopy(self)
        res = sim_game.apply_move(move)
        return {"resulting_state": res["new_state"], "reward_delta": res["reward_delta"]}

    def rank_preview(self, preview):
        state = preview["resulting_state"]
        return float(state["score"])
