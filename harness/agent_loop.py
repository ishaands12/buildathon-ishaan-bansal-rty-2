"""Run a model or decision policy through the generic game tools."""

import argparse
import json
from collections import deque
from pathlib import Path
from time import sleep

from harness.events import Events
from harness.memory import CRITIC, NOTES, Memory
from harness.tools import Tools

BUDGET = 200
FAILURE_THRESHOLD = 3
RECOVERY_NOTE = "Recheck legal moves, compare their simulations, and apply the highest-ranked move."


def first_legal(state, moves, tools):
    return moves[0]


def lookahead(state, moves, tools):
    previews = [(move, tools.simulate_move(move)) for move in moves]
    return max(previews, key=lambda item: tools.game.rank_preview(item[1]))[0]


def play(game, policy=lookahead, *, budget=None, events=None, delay=0,
         inject_failures=0, corrupt_once=False, notes_dir=NOTES):
    if budget is None:
        budget = getattr(game, "step_budget", BUDGET)
    memory = Memory.load(game.game_id, notes_dir)
    tools = Tools(game, memory.note, events, memory=memory, verify=True, corrupt_once=corrupt_once)
    tools.skill = memory.skill
    tools.lessons = memory.lessons[:]
    initial = {**game.get_state(), "strategy_note": memory.note}
    tools.emit("RUN_START", state=initial)
    tools.emit("SKILL_LOADED", hint=f"Loaded {game.game_id} skill.")
    tools.emit("MEMORY_LOADED", hint="Loaded the strategy note." if memory.note else "No saved strategy note.")
    history = deque([initial], maxlen=game.critic_interval + 1)
    failures = []
    recovery = None
    illegal = recoveries = rejected = 0
    critic = None
    for attempt in range(budget):
        moves = tools.legal_moves()["moves"]
        if not moves:
            break
        state = tools.get_state()
        if attempt < inject_failures:
            move = "invalid-demo-move"
        elif recovery:
            move = lookahead(state, moves, tools)
        else:
            move = policy(state, moves, tools)
        result = tools.apply_move(move)
        if not result["ok"]:
            rejected += 1
            kind = result["error"]["type"]
            illegal += (kind == "ILLEGAL_MOVE")
            event = tools.emit("VERIFY_FAIL" if kind == "VERIFY_FAIL" else "ERROR",
                               move=move, error_type=kind, hint=result["error"]["hint"])
            failures.append(event["id"] if event else None)
            if len(failures) >= FAILURE_THRESHOLD or kind == "VERIFY_FAIL":
                strategy = tools.update_strategy(RECOVERY_NOTE)
                recovery = (failures[:], strategy.get("event_id"))
                failures.clear()
        else:
            after = result["new_state"]
            tools.emit("SCORE", state=after, move=move, delta=result["reward_delta"])
            if recovery:
                error_ids, strategy_id = recovery
                tools.emit("RECOVERY", move=move, error_id=error_ids[-1],
                           related_ids=[reference for reference in [*error_ids, strategy_id] if reference],
                           hint=f"Applied {move} successfully after the strategy intervention.")
                recoveries += 1
                recovery = None
            failures.clear()
            history.append(after)
            memory.rolling_summary.append({"move": move, "score": after["score"]})
            memory.rolling_summary = memory.rolling_summary[-game.critic_interval:]
            if after["move_count"] % game.critic_interval == 0:
                note = tools.strategy_note or "Use verified lookahead to choose the next legal move."
                reason = "periodic review"
                if game.stalled(history[0], after):
                    note = "Progress stalled. Compare previews again and choose the move with the strongest outlook."
                    reason = "progress stalled"
                if hasattr(policy, "critique"):
                    if critic is None:
                        critic = CRITIC.read_text(encoding="utf-8").strip()
                    note = policy.critique(critic, memory, before=history[0], after=after) or note
                tools.emit("CRITIC", hint=reason)
                tools.update_strategy(note[:2048])
        if delay:
            sleep(delay)
    summary = {
        "state": tools.get_state(), "illegal_moves": illegal, "rejected_moves": rejected,
        "recoveries": recoveries, "terminal": not game.legal_moves(),
        "loaded_note": initial["strategy_note"],
    }
    if not summary["terminal"]:
        tools.emit("BUDGET", hint=f"Stopped after {budget} attempts.")
    else:
        memory.add_lesson(
            f"Score {summary['state']['score']} after {summary['state']['move_count']} moves. "
            f"{rejected} attempts rejected and {recoveries} interventions recovered."
        )
    tools.emit("RUN_END", **summary)
    return summary


def main():
    from games.registry import DEFAULT_GAME, DEFAULT_SEED, GAMES, make_game

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", default=DEFAULT_GAME, choices=GAMES)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--budget", type=int)
    parser.add_argument("--model", action="store_true", help="Use the configured model provider")
    parser.add_argument("--demo-error", action="store_true", help="Inject three invalid move proposals")
    parser.add_argument("--demo-corruption", action="store_true", help="Corrupt one reported score delta")
    parser.add_argument("--notes-dir", type=Path, default=NOTES)
    parser.add_argument("--trace", type=Path, help="Write the recorded event stream as JSON Lines")
    args = parser.parse_args()
    policy = lookahead
    if args.model:
        from harness.model import ModelPolicy

        policy = ModelPolicy()
    events = Events(history_limit=max(10000, (args.budget or 0) * 14)) if args.trace else None
    result = play(
        make_game(args.game, args.seed), policy, budget=args.budget, events=events,
        notes_dir=args.notes_dir, inject_failures=3 if args.demo_error else 0,
        corrupt_once=args.demo_corruption,
    )
    if args.trace:
        args.trace.parent.mkdir(parents=True, exist_ok=True)
        args.trace.write_text("".join(json.dumps(event) + "\n" for event in events.history), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
