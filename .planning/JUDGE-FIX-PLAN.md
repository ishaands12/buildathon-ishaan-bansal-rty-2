# Drizzy judge-fix plan

Target: verified fixes by **6:10 PM IST**, with five minutes reserved before the **6:15 PM IST** gate. Execute in priority order. The branch of work ends with an evidence update and a demo rehearsal.

## Starting point

The judge rerun passed 9 of 10 acceptance checks. The strict startup check failed because the critic prompt was read before the first turn. The audit also found that the live Wordle seed revealed the answer and a repeat recovery mislabeled an unchanged note. The tic-tac-toe builder probe returned HTTP 422 before creating any artifacts. The 1,000-game pilot recorded zero promoted policies.

Keep this pass focused on the existing five games, structured Quest Studio, telemetry, and replay gate. Continue using the local build unless publishing is separately authorized.

## Schedule

| IST | Priority | Work | Gate before advancing |
|---|---|---|---|
| 5:16–5:20 | P0 | Record the current harness hashes and preserve the judge results | Baseline and reproduction commands are available |
| 5:20–5:28 | P0 | Defer loading the critic prompt | Startup file trace and scheduled critic test pass |
| 5:28–5:42 | P0 | Keep the live Wordle answer independent of public seeds | Actual dashboard run, preview probes, and zero core diff pass |
| 5:42–5:50 | P1 | Correct the recovery note label | Browser shows both update and retention cases with working links |
| 5:50–5:55 | P1 | Align the README and demo claims with verified behavior | Builder, model, QM, and pilot descriptions match the evidence |
| 5:55–6:10 | Gate | Full rerun, two browser rehearsals, and evidence sign-off | 10/10 acceptance or a recorded blocker, plus the separate builder verdict |
| 6:10–6:15 | Buffer | Recover a failing verification or record the exact blocker | Freeze the evaluated files and retain the results |

If the schedule slips, preserve time for the P0 checks and the final rerun. Shorten the demo rehearsal and limit wording edits to the claims the judge flagged.

## P0 · Read the critic prompt at the first critic pass

**File** `harness/agent_loop.py`

1. Keep the per-game skill, strategy note, and empty turn history initialization as they are.
2. Move the critic prompt read into the scheduled critic branch and cache it for the current run. Read it only when the policy implements a critic. Keep the same critic cadence and pass the same context when the critic is invoked.
3. In the QA fixture, record startup file reads, verify that the skill and current game’s note are the two files read before the first move, and verify that the other game’s note and stale transcript remain unused. Add a fake critic policy that records its first scheduled invocation and receives the prompt at that point.

**Done when** the strict startup test passes and the fake critic first receives the prompt at its existing cadence. This is a generic startup change. Record its diff separately from the Wordle fix.

## P0 · Make the live Wordle answer private

**Files** `dashboard/server.py` and the QA fixture. Keep the engine’s seedable CLI path for offline tests and replay experiments.

1. For dashboard and HTTP Wordle runs, select the answer on the server from the word bank with a private random choice, independent of the public default seed and the caller’s `seed` field. Continue using public seeds for games whose play does not depend on a hidden answer.
2. Leave the private choice out of API responses, run metadata, notes, and stream events. Persist the public events needed for replay. Keep the public seed’s role clear in the game catalog and run archive.
3. Replace the indirect seed check with a test that drives the actual HTTP run. Stub the private chooser to return a known word that differs from the old public-seed prediction. Capture public frames before the first guess, verify both a default and a caller-supplied seed cannot select the answer, and check that the saved replay still opens. The later public guess history can reveal a correctly guessed word.
4. Re-run the 112 opening preview probes, the same-public-state probes, and the Wordle removal/reintegration test. Compare harness hashes immediately before and after this fix. Require an empty `harness/` diff for the Wordle changes.

**Done when** the private chooser is exercised by the real live path, no pre-guess response or event exposes its choice, previews remain answer-independent, and seeded CLI behavior remains reproducible.

## P1 · Report strategy updates accurately

**File** `dashboard/static/index.html`

1. Read the linked `STRATEGY.changed` flag when rendering the Memory step in the incident view. Use “strategy updated” for a changed note and “strategy retained” for an identical note. Keep both linked to the strategy event and preserve the rejected move and successful recovery links.
2. Change the repeat-recovery audit to verify the contract: the first run writes a changed note, the repeat emits `changed: false`, and the browser renders “strategy retained.” Keep the existing mid-run case as the positive test.

**Done when** Chromium can click through both incident variants and the stored note matches the visible state.

## P1 · Bring the demo and README in line with the build

- Introduce **Quest Studio as a structured blueprint editor**. Demonstrate editing and replaying an existing quest. Record the prose-to-tic-tac-toe builder check as failed. Turning prose into code is outside this fix pass.
- Describe dashboard play as deterministic ranked lookahead. Distinguish it from the CLI model mode and the saved one-shot model benchmark.
- Describe the learning gate as a tested promotion and rollback mechanism. Cite the pilot’s four rejected candidates and zero score gain. The original bare-versus-harness benchmark measures the benefit of having the harness.
- Describe cross-chat as component events plus external client replies. Live QM agent collaboration and public hosting remain pending. Link to the verified local dashboard for the rehearsal.

## Final gate

Run these commands from the project root and record exit codes, pass counts, and the paths of the relevant traces:

```bash
python3 -m pytest -q -s --tb=short out/judge_qa/test_judge.py
python3 -m pytest -q tests/test_dashboard.py
python3 -m pytest -q tests/test_core.py tests/test_healing.py tests/test_wordle.py tests/test_extensions.py tests/test_pilot.py
python3 -m harness.agent_loop --notes-dir out/judge_qa/final-notes --trace out/judge_qa/final-2048.jsonl
python3 -m harness.agent_loop --demo-corruption --notes-dir out/judge_qa/final-corrupt-notes --trace out/judge_qa/final-corruption.jsonl
shasum -a 256 harness/*.py
```

1. Expect all original acceptance checks to pass. Expect the expanded judge suite to retain the separate prose-builder failure. Report that failure explicitly alongside the acceptance score.
2. Rehearse the dashboard once with clean notes and once with the note persisted. Check a mid-run rejection, its linked recovery, both Memory labels, and the linked verification failure. Switch to Wordle and show the live rows.
3. Check that the regenerated benchmark table still matches its saved results, the pilot result still reads zero gain, and the original brief and start record remain unchanged. Keep the existing demo video identified as the original recording.
4. If a gate fails, record the command, observed output, and remaining risk in the acceptance record. Tick only the checks that passed this rerun.
