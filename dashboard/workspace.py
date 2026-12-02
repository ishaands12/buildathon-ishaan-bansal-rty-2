"""Persistent run history, linked messages, and replay-gated policies."""

import json
import multiprocessing
import os
import sqlite3
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from functools import partial
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
from tempfile import TemporaryDirectory

from games.registry import GAMES, make_game
from harness.agent_loop import play

SEEDS = (1, 7, 11)                        # screening seeds, shown with every trial
CONFIRM_SEEDS = tuple(range(2001, 2025))  # 24 independent seeds that decide a promotion
CONFIRM_Z = 2.0                           # paired mean delta must be 2 standard errors above 0
STEPS = (3, -3, 8, -8)                    # weight changes tried on each adapter feature
REASONS = ("completed run", "rejected proposals", "stalled progress")
PRIORITIES = {                            # reward-weight ladder for adapters without features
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


def decode(weight):
    """Policy weights as a dict. A bare number is the legacy reward weight."""
    if isinstance(weight, dict):
        return {name: float(value) for name, value in weight.items() if value}
    if isinstance(weight, str):
        pairs = (part.split("=") for part in weight.split())
        return {name: float(value) for name, value in pairs if float(value)}
    return {"reward": weight} if weight else {}


def encode(weights):
    """Canonical printable policy key. An empty adjustment is the number 0."""
    items = sorted((name, value) for name, value in weights.items() if value)
    return " ".join(f"{name}={value:+g}" for name, value in items) if items else 0


def weighted_move(state, moves, tools, weight=0):
    """Pick the preview with the best adapter rank plus the learned feature adjustments."""
    weights = decode(weight)
    game = tools.game

    def value(preview):
        total = game.rank_preview(preview)
        for name, amount in weights.items():
            if name == "reward":
                total += amount * preview["reward_delta"]
            else:
                total += amount * getattr(game, "preview_features", dict)(preview).get(name, 0)
        return total

    previews = [(move, tools.simulate_move(move)) for move in moves]
    return max(previews, key=lambda item: value(item[1]))[0]


def feature_names(game):
    """Names an adapter exposes for tuning, or [] for adapters with a fixed ranking."""
    try:
        instance = make_game(game, SEEDS[0])
        moves = instance.legal_moves()
        return sorted(instance.preview_features(instance.simulate_move(moves[0]))) if moves else []
    except Exception:  # adapters without the hook, or without an opening move
        return []


def next_candidate(game, weight, reason, trials, last_step=None):
    """Next neighbour of the active policy to test: (candidate, step, recheck).

    The first pass screens every neighbour once. Three screening seeds are a noisy
    filter, so a second pass sends candidates that failed only the screen straight
    to the confirmation seeds. A candidate rejected on confirmation is not retried.
    The run's evidence (reason) picks where in the list the search starts.
    """
    against = [trial for trial in trials if trial["against"] == weight]
    seen = [trial["candidate"] for trial in against]
    screened_only = [key for key in seen if seen.count(key) == 1
                     and next(t for t in against if t["candidate"] == key).get("stage") == "screen"]
    names = feature_names(game)
    if not names:
        options = [(item, None) for item in PRIORITIES.get(reason, PRIORITIES["completed run"])]
    else:
        weights = decode(weight)
        shift = (REASONS.index(reason) if reason in REASONS else 0) % len(names)
        steps = [(name, step) for step in STEPS for name in names[shift:] + names[:shift]]
        if last_step and tuple(last_step) in steps:  # keep moving in a direction that just paid off
            steps.insert(0, tuple(last_step))
        options = [(encode({**weights, name: weights.get(name, 0) + step}), (name, step))
                   for name, step in steps]
    options = [(key, step) for key, step in options if key != weight]
    for key, step in options:
        if key not in seen:
            return key, step, False
    for key, step in options:
        if key in screened_only and names:
            return key, step, True
    return None, None, False


def replay(job):
    """Play one fresh seeded game with a policy. Top-level so worker processes can run it."""
    game, weight, seed, *budget = job  # an optional fourth item overrides the adapter's attempt cap
    with TemporaryDirectory() as notes:
        result = play(make_game(game, seed), partial(weighted_move, weight=weight), notes_dir=notes,
                      budget=budget[0] if budget else None)
    return dict(score=result["state"]["score"], rejected=result["rejected_moves"],
                terminal=result["terminal"])


_POOL = None
POOLED_GAMES = frozenset(GAMES)  # adapters a freshly started worker process can import


def run_jobs(jobs):
    """Run replay jobs, in worker processes when there are enough to be worth it."""
    global _POOL
    jobs = list(jobs)
    if len(jobs) > 6 and all(job[0] in POOLED_GAMES for job in jobs):
        try:
            if _POOL is None:
                _POOL = ProcessPoolExecutor(max_workers=min(8, os.cpu_count() or 2),
                                            mp_context=multiprocessing.get_context("spawn"))
            return list(_POOL.map(replay, jobs))
        except Exception:  # e.g. a forged game the workers have not registered
            if _POOL is not None:
                _POOL.shutdown(wait=False, cancel_futures=True)
            _POOL = None
    return [replay(job) for job in jobs]


def compare(baseline, candidate):
    """Paired statistics for candidate minus baseline on the same seeds."""
    deltas = [new["score"] - old["score"] for old, new in zip(baseline, candidate)]
    spread = stdev(deltas) if len(deltas) > 1 else 0
    average = mean(deltas)
    z = average / (spread / sqrt(len(deltas))) if spread else (99.0 if average > 0 else 0.0)
    return dict(seeds=len(deltas), mean_delta=round(average, 2), wins=sum(d > 0 for d in deltas),
                losses=sum(d < 0 for d in deltas), z=round(max(-99.0, min(99.0, z)), 2),
                rejected_delta=sum(run["rejected"] for run in candidate)
                - sum(run["rejected"] for run in baseline))


def evaluate(workspace, game, *, reason="completed run", run_id=None, event_ids=(),
             confirm_seeds=CONFIRM_SEEDS, runner=run_jobs):
    """Test one candidate policy against the active one and promote it only on evidence.

    Stage 1 screens on the three SEEDS: the paired mean score must rise, wins must
    outnumber losses, and rejected moves must not increase. A candidate still alive
    at the attempt cap with a higher score counts as a win.
    Stage 2 confirms on separate seeds: the same conditions plus a paired mean delta
    at least CONFIRM_Z standard errors above zero. Only stage 2 can promote.
    Once every neighbour has been screened, candidates that failed only the screen
    get one confirmation run (recheck), because three seeds can hide a real gain.
    """
    current = workspace.policy(game)
    weight = current["weight"]
    candidate, step, recheck = next_candidate(game, weight, reason, current["trials"],
                                              current.get("last_step"))
    if candidate is None:
        return None
    cache = current.get("cache") or {}
    if cache.get("weight") != weight:
        cache = {"weight": weight, "runs": {}}
    tried = {}

    def measure(seeds):
        missing = [seed for seed in seeds if str(seed) not in cache["runs"]]
        results = runner([(game, weight, seed) for seed in missing]
                         + [(game, candidate, seed) for seed in seeds])
        for seed, result in zip(missing, results):
            cache["runs"][str(seed)] = result
        for seed, result in zip(seeds, results[len(missing):]):
            tried[str(seed)] = result
        return [cache["runs"][str(seed)] for seed in seeds], results[len(missing):]

    def passes(stats):
        return stats["mean_delta"] > 0 and stats["wins"] > stats["losses"] and stats["rejected_delta"] <= 0

    baseline, challenger = measure(SEEDS)
    pairs = [dict(seed=seed, baseline=old, candidate=new)
             for seed, old, new in zip(SEEDS, baseline, challenger)]
    screen = compare(baseline, challenger)
    confirm = None
    promoted = passes(screen) or (recheck and bool(confirm_seeds))
    if promoted and confirm_seeds:
        confirm = compare(*measure(confirm_seeds))
        promoted = passes(confirm) and confirm["z"] >= CONFIRM_Z
    gate = confirm or screen
    trial = dict(against=weight, candidate=candidate, pairs=pairs, promoted=promoted,
                 reason=reason, source_run=run_id, event_ids=list(event_ids),
                 stage="confirm" if confirm else "screen", recheck=recheck, screen=screen,
                 confirm=confirm,
                 gate_mean_delta=gate["mean_delta"], gate_wins=gate["wins"],
                 gate_losses=gate["losses"])
    if promoted:
        current["history"] = [*current.get("history", []), weight]
        current["weight"] = candidate
        current["version"] += 1
        current["last_step"] = list(step) if step else None
        cache = {"weight": candidate, "runs": tried}
    elif step and current.get("last_step") and tuple(current["last_step"]) == step:
        current["last_step"] = None
    current["cache"] = cache
    current["trials"] = [*current["trials"], trial]
    workspace.set_policy(game, current)
    return trial
