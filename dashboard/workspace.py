"""Persistent run history, linked messages, and replay-gated policies."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from games.registry import make_game
from harness.agent_loop import play

SEEDS = (1, 7, 11)
PRIORITIES = {
    "rejected proposals": (-1, 0, 1, 4, 12),
    "stalled progress": (4, 1, 12, 0, -1),
    "completed run": (1, -1, 4, 12, 0),
}


class Workspace:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, game TEXT, data TEXT);
                CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, run_id TEXT, data TEXT);
                CREATE TABLE IF NOT EXISTS policies (game TEXT PRIMARY KEY, data TEXT);
            """)

    def connection(self):
        return closing(sqlite3.connect(self.path, timeout=10, isolation_level=None))

    def save_run(self, run_id, game, data):
        with self.connection() as db:
            db.execute("INSERT INTO runs VALUES (?, ?, ?)", (run_id, game, json.dumps(data)))

    def run(self, run_id):
        with self.connection() as db:
            row = db.execute("SELECT data FROM runs WHERE id = ?", (run_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def runs(self):
        with self.connection() as db:
            rows = db.execute("""
                SELECT id, game, json_extract(data, '$.status'), json_extract(data, '$.seed')
                FROM runs ORDER BY rowid DESC LIMIT 40
            """).fetchall()
        return [dict(id=row[0], game=row[1], status=row[2], seed=row[3]) for row in rows]

    def message(self, run_id, role, message, event_id=None):
        data = dict(role=role, message=message, event_id=event_id)
        with self.connection() as db:
            cursor = db.execute("INSERT INTO messages(run_id,data) VALUES (?,?)",
                                (run_id, json.dumps(data)))
            return dict(id=cursor.lastrowid, **data)

    def conversation(self, run_id):
        with self.connection() as db:
            rows = db.execute("SELECT id,data FROM messages WHERE run_id=? ORDER BY id DESC LIMIT 200",
                              (run_id,)).fetchall()
        return [dict(id=row[0], **json.loads(row[1])) for row in reversed(rows)]

    def policy(self, game):
        with self.connection() as db:
            row = db.execute("SELECT data FROM policies WHERE game=?", (game,)).fetchone()
        return json.loads(row[0]) if row else {"weight": 0, "version": 0, "trials": []}

    def set_policy(self, game, policy):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO policies VALUES (?,?)", (game, json.dumps(policy)))


def weighted_move(state, moves, tools, weight=0):
    previews = [(move, tools.simulate_move(move)) for move in moves]
    return max(previews, key=lambda item:
               tools.game.rank_preview(item[1]) + weight * item[1]["reward_delta"])[0]


def evaluate(workspace, game, *, reason="completed run", run_id=None, event_ids=()):
    current = workspace.policy(game)
    weight = current["weight"]
    tested = {trial["candidate"] for trial in current["trials"] if trial["against"] == weight}
    candidates = [item for item in PRIORITIES[reason] if item != weight and item not in tested]
    if not candidates:
        return None
    candidate = candidates[0]

    def replay(value, seed):
        with TemporaryDirectory() as notes:
            result = play(make_game(game, seed),
                          lambda state, moves, tools: weighted_move(state, moves, tools, value),
                          notes_dir=notes)
        return dict(score=result["state"]["score"], rejected=result["rejected_moves"],
                    terminal=result["terminal"])

    pairs = [dict(seed=seed, baseline=replay(weight, seed), candidate=replay(candidate, seed))
             for seed in SEEDS]
    better = any(p["candidate"]["score"] > p["baseline"]["score"] for p in pairs)
    robust = all(p["candidate"]["score"] >= p["baseline"]["score"]
                 and p["candidate"]["rejected"] <= p["baseline"]["rejected"]
                 and (p["candidate"]["terminal"] or not p["baseline"]["terminal"]) for p in pairs)
    trial = dict(against=weight, candidate=candidate, pairs=pairs, promoted=better and robust,
                 reason=reason, source_run=run_id, event_ids=list(event_ids))
    if trial["promoted"]:
        current["history"] = [*current.get("history", []), weight]
        current["weight"] = candidate
        current["version"] += 1
    current["trials"] = [*current["trials"], trial]
    workspace.set_policy(game, current)
    return trial
