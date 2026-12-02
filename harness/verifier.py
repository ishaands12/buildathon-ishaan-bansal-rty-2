"""Predict a move on an isolated copy and restore a rejected live outcome."""

from copy import deepcopy


def apply_verified(game, move, *, corrupt=False):
    before = game.get_state()
    checkpoint = game.checkpoint()
    try:
        expected = deepcopy(game).apply_move(move)
        result = game.apply_move(move)
        if corrupt:
            result = {**result, "reward_delta": result["reward_delta"] + 1}
        error = game.verify_result(before, move, expected, result)
        if error:
            game.restore(checkpoint)
        return result, error
    except Exception:
        game.restore(checkpoint)
        raise
