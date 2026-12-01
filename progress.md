# Progress log

Newest entry first. See "Session handoff" in CLAUDE.md for when to update this file.

## 2026-12-01 (results report)

### What changed
- Branch `john/report` (from main after PR #9, stress test, merged). Deleted nothing.
- New `pixi run report` (`src/flowshop/report.py`): reads `results/comparison.csv`,
  `results/figures/comparison_bars.png`, `results/stress/`, and `results/stress_cv0.4/` and writes
  one self-contained `results/report.html` (inline CSS, the three existing PNGs embedded as
  base64, no internet, no timestamp so the same results give the same file). Sections: decision,
  deterministic comparison with a size paragraph whose wording is chosen from the data, stress
  test at both CVs, and John and James's recommendation.
- Every number in the report is read from the results files; a test edits copies of the files
  and checks that the report follows them.

### Test results
`pixi run test`: 159 passed (12 in tests/test_report.py). Reviewer subagent findings fixed (typed-in count, false run-time claim, rule time limit, stress-plan cross-check, BOM, absolute paths, brittle tests).

### Current best scores
Unchanged (see the stress test entry below).

### Next steps
- Recommendation filled in with John's text (word for word); every number is generated from the
  results and each word claim is checked (report stops if one becomes false). 21 of 22 numbers
  matched John's text; "about 15 seconds" generates as 16 (IG large run time 15.654 s), and we
  decided to keep the generated 16.
- The decision paragraph in the report was drafted by the agent; guide 2.1 wants the README's
  opening paragraph in our own words, so rewrite it there and consider reusing it here.

## 2026-12-01 (stress test)

### What changed
- Branch `john/stress-test` (from main after PR #8).
- New `pixi run stress` (`src/flowshop/stress.py`), guide Section 2.7: processing times x
  independent lognormal factor (mean 1, CV 0.2), 30 scenarios from seed 52206, saved to
  `results/stress/scenarios/` before any method runs. Each scenario is a full copy of
  development_medium; realized times at full precision; scenario schema.json declares
  processing_time as `number`. Both plans (rule, IG default) come from `pixi run solve`, are
  executed with the brief's fixed-plan rule, and every executed schedule is checked with
  `pixi run check --report`. Outputs: `stress_per_scenario.csv`, `stress_summary.csv`,
  `stress_per_scenario.png`. `executed/` is gitignored (regenerated, about 6 MB); plans,
  scenarios, CSVs, and plots are committed.
- `--cv` option (default 0.2; other values write to `results/stress_cv<CV>/`) and
  `--regenerate`. Saved scenarios are SHA-256 verified and reused instead of redrawn.
- Reviewer subagent findings fixed (details in agent_log.md). Deleted the old untracked
  `out_large/` test-run folder.
- `plots.py`: new `stress_chart` / `save_stress`. README: Stress test section with both tables.
- Reruns gave byte-identical scenarios and results. Run time about 37 s per CV.

### Test results
`pixi run test`: 147 passed (10 in tests/test_stress.py).

### Current best scores
Deterministic unchanged: hand_checkable 233, small 21, medium 58, large 4246.
Stress (medium, 30 scenarios): rule TWT mean 3277.0 / P90 4371.9, waiting mean 2375.5 / P90
2764.5; IG TWT mean 271.4 / P90 400.3, waiting mean 1279.2 / P90 1429.4. 0 infeasible for both.
IG better on both measures in 30 of 30 scenarios.
CV 0.4: rule TWT mean 5370.9 / P90 8103.3, waiting 3107.2 / 3853.7; IG TWT mean 1482.0 / P90
2546.3, waiting 2208.8 / 2777.6. IG still better in 30 of 30, but its edge in mean TWT drops
from 92% to 72%.

### Next steps
- James: pull, run `pixi run stress` (no `--regenerate`) on the Mac; it should report "Reused
  saved (SHA-256 verified)" and give the same summary numbers.
- Write the recommendation (guide Section 2.8). The CV 0.4 run supplies the "condition under
  which it would change" discussion: IG's edge shrinks as variability grows.

## 2026-10-20 (prototype plan, guide revised October 14)

### What changed
- Branch `john/prototype-plan` (from main after PR #7, tuned defaults, merged).
- docs/team-project-guide.pdf and docs/option-6-brief.pdf replaced with the October 14 release
  (guide page 1: "Revised October 14, 2026"; the brief's text is unchanged). The prototype is
  now a check-in on our methods; tests 2 and 3, the three-instance comparison, and naming the
  uncertain input move to the final submission.
- New docs/prototype_plan.md: each Section 4.1 criterion with evidence, real command output,
  the comparison table, an 8:45 video outline with commands, and a checklist with owners.
- Checked by brute force: 233 is the best of all 720 orders on hand_checkable (one order).
- No method code changed.
- Run time display: `cli.py` prints 6 decimals and adds "(includes numba load and compile)"
  only for Iterated Greedy; `compare.py` writes runtime_s with 6 decimals, so the rule shows
  0.000020 s on hand_checkable instead of 0.0. Two tests added or extended. `pixi run compare`
  rerun: every measure unchanged, figures byte-identical, only runtimes changed.
- Plan: hand_checkable Gantt charts and the J005 trade added to the method segment; John's
  walk-through is now the Windows encoding fix (fast_eval as backup).

### Test results
`pixi run test`: 137 passed. All demo commands in the plan were run; every decision feasible.

### Current best scores
Unchanged: hand_checkable 233, small 21, medium 58, large 4246 (rule 281, 1417, 2371, 23015).

### Next steps
See the checklist at the end of docs/prototype_plan.md. Most urgent: James confirms the tuned
defaults give the same scores on the Mac; README opening paragraph and method write-up.

## 2026-10-19 (tuning finished, tuned defaults)

### What changed
- Branch `john/tuned-defaults` (from main after PR #6).
- Tuning grid finished: 180 runs, 540 rows in results/tuning.csv (now committed). Before
  resuming, two finished runs were rerun with main's code and matched the stored rows
  exactly (except runtime), so all 540 rows come from the same Iterated Greedy code.
- All 540 decisions rebuilt from their sequences and checked with the independent checker:
  540 pass, TWT matches on every row. Written into the `checker` column.
- Tuner subagent ranked the 36 settings (weights small 0.2, medium 0.4, large 0.4; large
  runtime under 2 min; worst seed and spread; convergence). Main session verified its
  numbers. John approved d = 6, Tp = 0.8, 1000 iterations, seed 522.
- `iterated_greedy.Settings` defaults changed from d = 4, Tp = 0.4 to d = 6, Tp = 0.8
  (iterations 1000 and seed 522 unchanged).
- README: new Tuning section (grid, seeds, ranking, top 5, why rank 4 over rank 1, seed
  522 not a tuning seed). findings.md: tuning summary and new-default results.
  agent_log.md: tuning mistakes. `pixi run compare` rerun: comparison.csv and two IG
  figures updated.

### Test results
`pixi run test`: 136 passed, 0 warnings. `pixi run check` on the new-default decisions for
hand_checkable and all three development instances: all feasible.

### Current best scores (IG tuned defaults, checker-verified)
hand_checkable 233 (rule 281), development_small 21 (1417), development_medium 58
(2371), development_large 4246 (23015). Large takes about 12.5 s on John's laptop;
estimated size 60 about 6 s.

### Next steps
1. James reviews the john/tuned-defaults pull request; merge to main.
2. Make `pixi run tune` run the checker on each decision itself (see agent_log.md), so the
   `checker` column is reproducible from the repo.
3. Prototype: record the video (at most 10 minutes) with a fresh instance copied to a new
   path, both methods, the checker, the comparison, the uncertain input (processing
   times), and each member's walk-through of one agent-drafted component. Fix the
   "includes numba load" note that also prints for the rule.
4. README: opening paragraph on the decision in our own words (guide 2.1) and the method
   write-up for both methods (guide 2.3).

## 2026-10-19 (compare)

### What changed
- Branch `james/compare`, rebased onto `main` after Iterated Greedy merged (PR #5). Conflicts
  resolved: pixi.toml keeps `check`, `tune`, and `compare = "python -m flowshop.compare"`;
  progress.md and agent_log.md keep every entry from both branches.
- `pixi run compare` (`src/flowshop/compare.py`): for methods rule and ig, on hand_checkable
  and the three development instances, runs `pixi run solve <inst> results/runs/<m>/<inst>
  --method <m>`, then `pixi run check ... --report check_report.json`. Writes
  `results/comparison.csv`: method, instance, jobs, stages, feasible, total weighted tardiness,
  total waiting, makespan, runtime_s, time_limit_s, stopping_rule, cpu, note. Measures come
  only from the checker report; runtime, time limit and stopping rule come from summary.txt
  (the checker cannot recompute them; the guide asks the comparison to state the time limit).
  A method missing from `solve --help` is skipped with a message (ig today).
- Checker: new `--report <file.json>` option (status, violations, stage order, sequence, every
  operation's start and completion as the decision gives them, and the measures computed from
  those same values). For an infeasible decision `measures` is null and the values are under
  `diagnostic_measures`. An old report is deleted before checking. Exit 3 now means the checker
  itself failed, so a crash can never look like "infeasible" (1). Checks are unchanged; it still
  imports nothing from flowshop.
- Reviewer subagent run on the checker change; fixes for its findings are listed in agent_log.md.
- `src/flowshop/plots.py`: Gantt per method for hand_checkable and development_small (one row
  per stage, one color per job, the same at every stage; job ids on bars) and
  `comparison_bars.png` (one panel per instance and measure, each with its own scale). Charts
  read only checker reports. Colors: validated categorical palette for up to 8 jobs, an ordinal
  blue ramp by sequence position past 8 (development_small has 15 jobs).
- `results/runs/` is git-ignored. `results/comparison.csv` and `results/figures/` (4 Gantt
  charts and comparison_bars.png) are committed from the run below.

### Test results
`pixi run test`: 136 passed. `pixi run compare` on an Apple M2 (13 s for all eight runs; IG
defaults: 1000 iterations, fixed seed, 480 s safety cap). All eight decisions are feasible per
the checker, and the values match John's checker-verified numbers:

| instance | rule TWT | IG TWT | rule waiting | IG waiting | IG runtime (s) |
|---|---|---|---|---|---|
| hand_checkable | 281 | 233 | 13 | 37 | 0.19 |
| development_small | 1417 | 21 | 732 | 261 | 0.36 |
| development_medium | 2371 | 58 | 2040 | 1010 | 1.09 |
| development_large | 23015 | 4276 | 7863 | 3722 | 7.99 |

IG lowers weighted tardiness on all four instances. Waiting also drops on the three development
instances but rises on hand_checkable (13 to 37), a tradeoff to mention in the comparison.

### Current best scores
IG (checker-verified): hand_checkable 233, development_small 21, development_medium 58,
development_large 4276.

### Next steps
1. John reviews PR #4; then mark it ready and merge.
2. Stress test (30 scenarios on development_medium, saved to files first).

## 2026-10-19 (main merged into john/iterated-greedy; IG checker-verified)

### What changed
- Merged main (James's checker, PR #2, and loader fixes, PR #3) into
  john/iterated-greedy. Conflicts in README, agent_log.md, pixi.toml, and progress.md
  were resolved by keeping both sides. cli.py merged cleanly and keeps both James's
  "output not inside input" check and the IG default.
- tests/test_iterated_greedy.py: test_zero_jobs now builds an empty instance directly,
  because the loader now rejects a jobs.csv with no rows (James's fix for finding 3).
- README Commands section now lists solve (with --method), check, test, and tune.
- findings.md: checker-verified comparison of IG and the rule on all four instances.

### Test results
`pixi run test`: 115 passed (61 from this branch plus James's checker and loader-fix
tests). `pixi run check` on all 8 decisions (IG and rule, four instances): all feasible,
and the checker's TWT equals each method's own TWT.

### Current best scores (checker-verified; IG provisional defaults)
hand_checkable 233 (rule 281), development_small 21 (1417), development_medium 58
(2371), development_large 4276 (23015). IG on large took 10.8 s this session.

### Next steps
1. James reviews the john/iterated-greedy pull request; merge to main.
2. Finish tuning: `pixi run tune` resumes at run 86 of 180 (about 1.5 hours, laptop idle),
   then the tuner subagent, pick defaults, and commit the complete results/tuning.csv.
   Add a step that runs the checker on every tuning decision and fills the `checker`
   column.
3. Prototype plan (video of at most 10 minutes), `pixi run compare`, and the README
   method write-up (guide 2.1 and 2.3).

## 2026-10-19 (tuning started, not finished)

### What changed
- The full tuning grid (`pixi run tune`) was started on John's laptop and stopped on
  purpose after 85 of 180 runs (255 of 540 rows): all of development_small and 25 of 60
  development_medium runs. None of development_large has run.
- `pixi run tune` is now resumable: runs that already have every iteration row in
  results/tuning.csv are skipped. Rows of a run that stopped partway, and a cut-off last
  line, are dropped and that run is redone. Results are deterministic, so a resumed grid
  gives the same rows as an uninterrupted one (except runtimes). `--fresh` starts over.
- The partial results/tuning.csv stays on John's laptop only. It is not committed.

### Test results
`pixi run test`: 61 passed (adds resume tests: skips finished runs, same rows as an
uninterrupted run, cleans a partial run and a cut-off line, refuses a file with other
columns).

### Current best scores
Unchanged from the previous entry (IG provisional defaults: hand_checkable 233,
small 21, medium 58, large 4276; not yet checker-verified).

### Next steps
1. Tuning: run `pixi run tune` again on John's laptop to finish the remaining 95 runs
   (35 medium, 60 large; about 1.5 hours). Keep the laptop otherwise idle, since
   runtime is recorded. Then analyze with the tuner subagent, pick defaults, and commit
   the complete results/tuning.csv.
2. James's checker: merge it, run it on the rule's and IG's decisions for all four
   instances, and fill in the `checker` column of the tuning rows.
3. Prototype plan: video of at most 10 minutes (fresh instance copied to a new path,
   both methods, checker confirming both, initial comparison on at least three
   instances, the uncertain input we will vary, and each member's walk-through of one
   agent-drafted component). Also: `pixi run compare`, the README method write-up
   (guide 2.1 and 2.3), and the open loader fixes.

## 2026-10-19 (Iterated Greedy)

### What changed
- Branch `john/iterated-greedy` (from `john/rule-to-beat`).
- numba added through pixi (locked for win-64, osx-arm64, osx-64).
- `src/flowshop/fast_eval.py`: numba versions of the schedule.py timing with
  cache=True and the prefix shortcut (insert at k: only recompute from k onward).
  schedule.py stays the plain-Python reference.
- `src/flowshop/iterated_greedy.py`: EDD start, NEH-style insertion in EDD order, then
  destruction, construction, local search, and constant-temperature acceptance; stops
  on iteration count with a safety time cap. Never worse than EDD. Supports iteration
  checkpoints for tuning.
- `solve` now defaults to Iterated Greedy (`--method rule` still available), with
  `--iterations --d --seed --tp --time-limit`. Reported time includes numba compile.
- `src/flowshop/tune.py` and `pixi run tune`: grid d 2/4/6/8, iterations
  500/1000/2000, Tp 0.2/0.4/0.8, seeds 1 to 5, dev instances only. Writes
  results/tuning.csv.
- Reviewer findings fixed or documented (see agent_log.md). README documents the
  temperature scaling as our assumption and the other adaptations.

### Test results
`pixi run test`: 58 passed (numba matches schedule.py exactly on all four instances,
prefix shortcut matches full recompute, IG never worse than EDD, same seed same
decision across processes, edge cases, tune checkpoints equal shorter runs).

### Current best scores (IG provisional defaults; not yet checker-verified)
hand_checkable 233 (rule 281), development_small 21 (1417), development_medium 58
(2371), development_large 4276 (23015). Large takes about 25 s.

### Next steps
1. Analyze results/tuning.csv with the tuner subagent; pick defaults.
2. Run James's checker on every decision (tuning rows have checker = pending).
3. Ask the Mac teammate to run `pixi run solve` on development_small and compare
   decision.json with ours (cross-platform reproducibility).
4. Loader fixes from the first review; README method write-up (guide 2.3).

## 2026-10-19 (loader fixes)

### What changed
- Branch `james/loader-fixes`, rebased onto `main` after the checker merge (PR #2). Closes the five open loader findings from the
  first review:
  - Finding 1: a short row names the columns with no value
    (`jobs.csv, column weight, line 3: no value ...`); a long row names the last column.
  - Finding 3: a jobs.csv or stages.csv with a header but no rows is rejected.
  - Finding 4: integer and number patterns use `[0-9]`, not `\d`, which also matched
    non-ASCII digits that int() and float() accept.
  - Finding 5: extra columns declared in schema.json must have a known type.
  - Finding 6: `solve` refuses an output directory inside the input directory (it refused
    only the same directory before).
- One test per fix in tests/test_loader.py (8 new tests). Each fix test fails on the old code.

### Test results
`pixi run test`: 87 passed (79 on main with the checker + 8 new).

### Current best scores
Unchanged (rule to beat): hand_checkable 281, development_small 1417,
development_medium 2371, development_large 23015.

### Next steps
1. Merge james/loader-fixes (PR #3) after John's review. The progress.md conflict with the
   checker entry is already resolved in the rebase (both entries kept).
2. Iterated Greedy with NEH-style insertion, fixed seed, iteration-count stopping; make it the
   solve default and check every decision it writes with `pixi run check`.

## 2026-10-19 (checker)

### What changed
- Branch `james/checker` (from `main` after the rule-to-beat merge).
- `src/flowshop/checker.py`: independent checker. It imports nothing from `flowshop`, not even
  the loader, and reads the CSVs itself with its own stage order taken from the `sequence`
  column. It checks: each input job exactly once in the sequence (unknown or extra jobs
  rejected); each job-stage pair exactly once in the schedule with job_id, stage_id, start and
  completion present and numeric; durations match within 1e-8; release and stage precedence;
  no overlap on a stage; the same order on every stage. It names the job and stage for each
  violation. It ignores any other keys (for example objective values a method reports) and
  recomputes total weighted tardiness, total waiting and makespan from the decision.
  Exit 0 feasible, 1 infeasible, 2 cannot read the input or decision file.
- `pixi run check <input_dir> <decision.json>` task. The README documents solve, check and test.
- `tests/test_checker.py`: the four requested cases plus tolerance boundaries, each
  constraint, malformed decisions, ignored self-reported values, and two independence tests
  (no flowshop import in the source; importing the checker loads no other flowshop module).
- Reviewer subagent findings fixed (see agent_log.md). Not changed: the checker does not
  enforce schema.json integer types on input (the loader does; the checker only needs numbers),
  and `int()` is applied to input numbers only when they are already exact integers, which
  changes no value.
- docs/team-project-guide.pdf in the repo is the October 7 revision. The task mentioned an
  October 14 revision; if one exists, it should be added to docs/ and rechecked.

### Test results
`pixi run test`: 79 passed. Checker runs:
(a) worked example: feasible, TWT 281, waiting 13, makespan 139.
(b) rule on development_small: feasible, TWT 1417 (waiting 732, makespan 417).
(c) J003 at S2 start changed 72 to 73: infeasible, duration violation at J003/S2.
(d) J002 and J005 swapped in the sequence only: infeasible, same-sequence violation at S1 to S4.
The rule's decisions on development_medium and development_large are also feasible.

### Current best scores (rule to beat, now checker-verified)
hand_checkable 281, development_small 1417, development_medium 2371,
development_large 23015 (total weighted tardiness).

### Next steps
1. Merge james/checker into main after review.
2. Loader fixes from the earlier review (see the rule-to-beat entry below).
3. Iterated Greedy with NEH-style insertion; check every decision it writes with
   `pixi run check`.


## 2026-10-19 (rule to beat)

### What changed
- Branch `john/rule-to-beat` (from `loader`). James is building the checker on his own
  branch with his own Claude Code; this branch does not touch the checker.
- `src/flowshop/schedule.py`: method-side timing (start = later of job ready and
  machine free; completion = start + processing time; no rounding) plus total weighted
  tardiness and total waiting. Iterated Greedy will reuse it. The checker must not
  import it.
- `src/flowshop/rule_to_beat.py`: earliest due date order, ties by job id (string order).
- `src/flowshop/decision.py`: writes decision.json in the solution.json structure.
- `src/flowshop/cli.py`: solve now writes decision.json and summary.txt. `--method`
  option with `rule` as the only choice and current default. When Iterated Greedy is
  added, it must become the default.
- Loader test for valid input now confirms decision.json is written (closes reviewer
  finding 2).
- findings.md: rule-to-beat baseline table.

### Test results
`pixi run test`: 33 passed. Required test 1 (`test_rule_reproduces_worked_example`)
matches the sequence and all 24 starts and completions in worked-example/solution.json,
with total weighted tardiness 281 and waiting 13. Tests 2 and 3 pass.

### Current best scores (rule to beat; not yet checker-verified for dev instances)
hand_checkable 281, development_small 1417, development_medium 2371,
development_large 23015 (total weighted tardiness).

### Next steps
1. When James's checker is merged, run it on the rule's decisions for all four instances.
2. Loader fixes from the review on a small branch: name columns for rows with the wrong
   number of values (finding 1), reject zero stages or zero jobs (3), `[0-9]` in the
   integer pattern (4), unknown extra column types (5), block an output folder inside
   the input folder (6).
3. Iterated Greedy with NEH-style insertion, fixed seed, iteration-count stopping;
   make it the solve default. Then `pixi run tune` and the tuner subagent.

## 2026-10-19

### What changed
- Project setup: Pixi environment (Python 3.12, pandas, numpy, matplotlib, pytest) for
  win-64, osx-arm64, and osx-64, with pixi.lock committed. `.gitattributes` with
  `* text=auto`. Empty `agent_log.md` and `findings.md`.
- Loader (`src/flowshop/loader.py`): runs the four input checks from the guide (files
  and columns present, schema.json types and non-empty values, referenced ids exist,
  positive processing times), plus structural checks (unique ids, one time per
  job-stage pair, stage sequence 1..n). Reports every problem at once, each naming the
  file and column. Values are read as text first and never rounded or filled in.
- Solve command (`pixi run solve <input_dir> <output_dir>`, `src/flowshop/cli.py`):
  deletes a stale decision.json in the output folder, runs the loader, exits 1 on
  malformed input with no decision.json. On valid input it prints "Input OK" and
  writes nothing yet, because no method exists.
- CLAUDE.md: added Option 6 specifics, Agents, and Session handoff sections.
- Subagents in `.claude/agents/`: `reviewer` (read-only review against the docs) and
  `tuner` (runs and analyzes `pixi run tune`; stops if the task does not exist).
- `compare` and `plot` Pixi tasks are still placeholders. A visuals module is planned
  (Gantt per stage, per-job weighted tardiness bars, method comparison) and will use
  the checker's recomputed times, not a method's totals.

### Test results
`pixi run test`: 27 passed (26 loader tests, including required tests 2 and 3, plus one
environment check). Manual runs: edge_case rejected with exit 1 and no decision.json;
hand_checkable and development_large load with exit 0.

### Current best scores
None yet. No method exists. Target to reproduce first: the rule to beat gives total
weighted tardiness 281 and total waiting 13 on hand_checkable (worked example).

### Next steps
1. Act on the reviewer's findings for the loader (review was running at handoff).
2. On a new `methods` branch: rule to beat plus required test 1 (reproduce
   worked-example/solution.json and metrics.json exactly).
3. Independent checker (never imports method code).
4. Iterated Greedy with NEH-style insertion, fixed seed, iteration-count stopping.
   Use numpy for schedule evaluation and time one development_large run early.
5. `pixi run tune` (grid: d in 2, 4, 6, 8; iterations 500, 1000, 2000; 5 seeds;
   small, medium, large), then the tuner subagent.
