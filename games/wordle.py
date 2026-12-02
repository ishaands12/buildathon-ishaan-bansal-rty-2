"""Word-guessing adapter with candidate-only lookahead."""

from collections import Counter
from math import log2
from pathlib import Path
from random import Random

from games.base import GameInterface

WORDS = tuple(Path(__file__).with_name("words.txt").read_text(encoding="utf-8").split())
MAX_GUESSES = 6


def feedback(guess, answer):
    marks = ["gray"] * len(answer)
    unmatched = Counter()
    for index, (guess_letter, answer_letter) in enumerate(zip(guess, answer)):
        if guess_letter == answer_letter:
            marks[index] = "green"
        else:
            unmatched[answer_letter] += 1
    for index, letter in enumerate(guess):
        if marks[index] != "green" and unmatched[letter]:
            marks[index] = "yellow"
            unmatched[letter] -= 1
    return tuple(marks)


class Wordle(GameInterface):
    game_id = "wordle"
    step_budget = 15
    critic_interval = 2

    def __init__(self, seed=0, *, answer=None):
        self._answer = answer if answer is not None else Random(seed).choice(WORDS)
        if self._answer not in WORDS:
            raise ValueError("The answer must be in the candidate list.")
        self.candidates = list(WORDS)
        self.history = []
        self.solved = False

    def get_state(self):
        return {
            "game": self.game_id, "feedback": [
                {"guess": guess, "marks": list(marks)} for guess, marks in self.history
            ],
            "score": MAX_GUESSES + 1 - len(self.history) if self.solved else 0,
            "move_count": len(self.history), "candidate_count": len(self.candidates),
            "solved": self.solved,
        }

    def legal_moves(self):
        if self.solved or len(self.history) == MAX_GUESSES:
            return []
        return self.candidates[:]

    def _validate(self, move):
        if move not in self.legal_moves():
            raise ValueError("Choose a word from the remaining candidates.")

    def apply_move(self, move):
        self._validate(move)
        marks = feedback(move, self._answer)
        self.history.append((move, marks))
        self.solved = all(mark == "green" for mark in marks)
        self.candidates = [] if self.solved else [
            word for word in self.candidates if feedback(move, word) == marks
        ]
        state = self.get_state()
        return {"ok": True, "new_state": state, "reward_delta": state["score"]}

    def simulate_move(self, move):
        self._validate(move)
        counts = Counter(feedback(move, candidate) for candidate in self.candidates)
        return {"resulting_state": {"partition_sizes": sorted(counts.values(), reverse=True)},
                "reward_delta": 0}

    def verify_result(self, before, move, expected, result):
        mismatch = super().verify_result(before, move, expected, result)
        if mismatch:
            return mismatch
        state = result["new_state"]
        last = state["feedback"][-1]
        if (last != {"guess": move, "marks": list(feedback(move, self._answer))}
                or state["candidate_count"] >= before["candidate_count"]
                or result["reward_delta"] != state["score"] - before["score"]):
            return "Expected duplicate-aware feedback, fewer candidates, and a consistent score."
        return None

    def rank_preview(self, preview):
        sizes = preview["resulting_state"]["partition_sizes"]
        total = sum(sizes)
        entropy = -sum((count / total) * log2(count / total) for count in sizes)
        return -max(sizes) + 0.01 * entropy

    def stalled(self, before, after):
        return after["candidate_count"] * 2 > before["candidate_count"]
