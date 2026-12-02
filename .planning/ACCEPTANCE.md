# ACCEPTANCE CHECKS (run at 6:15 before evals, tick each)
- [x] One command runs a full 2048 game with the harness.
- [x] Dashboard shows live board and event feed with colored events.
- [x] An error is shown, then its recovery, linked in the feed.
- [x] strategy_note changes are visible in the feed and saved to state/notes/2048.md.
- [x] A new run starts fresh and loads only skill + notes.
- [x] VERIFY_FAIL fires on a corrupted result.
- [x] Wordle runs with no change to harness/ files.
- [x] simulate_move in Wordle never leaks the answer.
- [x] evals/results.json exists; slide table filled from it.
- [x] Chess not started.

All ten checks passed by 4:24 PM IST. See phase gate records under `phases/`, the live dashboard tests, and `evals/slide.md` for evidence. The event traces are `out/acceptance-2048.jsonl`, `out/acceptance-corruption.jsonl`, and `out/acceptance-wordle.jsonl`.

## Judge-fix rerun · 5:22 PM IST

All ten checks passed again after the judge fixes. Check 5 failed in the 5:11 PM judge audit because `prompts/critic.txt` was read before the first move; it now passes.

| Command | Result |
|---|---|
| `python3 -m pytest -q -s --tb=short out/judge_qa/test_judge.py` | 9 passed, 1 failed (the prose builder probe, outside the ten checks) |
| `python3 -m pytest -q tests/test_dashboard.py` | 5 passed, exit 0 |
| `python3 -m pytest -q tests/test_core.py tests/test_healing.py tests/test_wordle.py tests/test_extensions.py tests/test_pilot.py tests/test_ethics.py tests/test_evals.py` | 22 passed, exit 0 |
| `python3 -m harness.agent_loop --notes-dir out/judge_qa/final-notes --trace out/judge_qa/final-2048.jsonl` | 5,280 points, 367 moves, 512 tile, 0 illegal, ended naturally |
| `python3 -m harness.agent_loop --demo-corruption ... --trace out/judge_qa/final-corruption.jsonl` | `VERIFY_FAIL #13`, recovery linked to `#13` |

- **Critic prompt.** Startup now reads the skill and the current game's note, nothing else. A fake critic first receives the prompt at move 10, and the file is read once.
- **Wordle.** Dashboard and HTTP runs choose the answer privately on the server. Public seed 11 would predict `noble`; live runs with stubbed answers `adore` and `zebra` produced 229 identical pre-guess frames, with a default and a caller-supplied seed. Seeded CLI Wordle still solves in three guesses.
- **Strategy label.** A first recovery shows "strategy updated"; a repeat with the same saved note emits `changed: false` and Chromium shows "strategy retained" with three working links.
- **Core diff.** `harness/agent_loop.py` changed for the critic fix (generic, three lines). The Wordle fix touched `dashboard/server.py` only; the other six `harness/` hashes match `out/judge_qa/harness-hashes-before.txt`.
- **Still failing, reported separately.** Prose-to-tic-tac-toe builder: HTTP 422, no skill, adapter, or schema scaffolded, no move played. Quest Studio is a JSON blueprint editor.
- **Unchanged.** Benchmark table matches `evals/results.json`. The pilot still reads zero promotions and zero gain. `RTY-BRIEF.md` and `START.md` are untouched. `out/final.mp4` is the original 4:31 PM recording and predates these fixes.
