"""Available game adapters and the demo default."""

from games.game2048 import Game2048
from games.line_four import LineFour
from games.mine_survey import MineSurvey
from games.quest import Quest
from games.wordle import Wordle

DEFAULT_GAME = Game2048.game_id
DEFAULT_SEED = 11
GAMES = {adapter.game_id: adapter for adapter in (Game2048, Wordle, LineFour, MineSurvey, Quest)}


def make_game(name, seed):
    return GAMES[name](seed)
