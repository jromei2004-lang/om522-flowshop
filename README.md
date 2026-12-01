# om522-flowshop

Team: John Romei, James Conte

OM 522 Option 6 flow shop decision tool

## Commands

- `pixi run solve <input_dir> <output_dir>` writes `decision.json` and `summary.txt`. It runs
  Iterated Greedy with fixed default settings; `--method rule` runs the rule to beat instead.
- `pixi run check <input_dir> <decision.json>` runs the independent checker. It reads only
  the input CSV files and the decision file, reports each violated constraint with its job
  and stage, and recomputes total weighted tardiness, total waiting between stages, and
  makespan. Exit status: 0 feasible, 1 infeasible, 2 the input or decision file cannot be read.
- `pixi run compare` runs every method through `pixi run solve --method <m>` on
  hand_checkable and the three development instances, checks each decision with
  `pixi run check --report`, and writes `results/comparison.csv` (feasibility, total weighted
  tardiness, total waiting, makespan, runtime, CPU) plus Gantt charts and a comparison bar chart
  in `results/figures/`. All measures and chart times come from the checker's report, not from
  a method's own output. A method that `solve` does not offer yet is skipped with a message.
- `pixi run stress` runs the stress test of both fixed plans on development_medium (see
  "Stress test" below) and writes everything to `results/stress/`. `--cv 0.4` runs it at another
  coefficient of variation and writes to `results/stress_cv0.4/` instead. Saved scenarios are
  verified and reused; `--regenerate` redraws them from the seed.
- `pixi run report` writes `results/report.html`, one self-contained page (no internet needed)
  with the decision, the deterministic comparison, both stress tests, and the recommendation.
  Every number is read from `results/comparison.csv`, `results/stress/`, and
  `results/stress_cv0.4/`, so rerun it after `pixi run compare` or `pixi run stress`.
- `pixi run test` runs all tests.
- `pixi run tune` runs the Iterated Greedy tuning grid on the development instances and
  writes `results/tuning.csv`. It is resumable: finished runs are skipped.

## Tuning

Default settings: d = 6 jobs removed per iteration, Tp = 0.8, 1000 iterations, seed 522.

**Grid.** `pixi run tune` ran every combination of d (2, 4, 6, 8), Tp (0.2, 0.4, 0.8), and
iterations (500, 1000, 2000), with 5 seeds (1 to 5) each, on development_small, medium, and
large only. That is 36 settings and 540 decisions in `results/tuning.csv`. Each 2000-iteration
run also recorded its best sequence at 500 and 1000 iterations, which equals a separate shorter
run with the same seed (tested). Every one of the 540 decisions was rebuilt from its stored
sequence and passed the independent checker with the same weighted tardiness (`checker`
column).

**How we ranked.** Score = weighted average of each instance's mean gap versus the rule to beat
over the 5 seeds, with weights small 0.2, medium 0.4, large 0.4, because the held-out case has 60
jobs and small is solved equally by every setting (TWT 21). We kept only settings whose slowest
large-instance run was under 2 minutes (all 36 passed; the slowest was 38 s). We also looked at
the worst seed and the spread between seeds, so a setting that got lucky once does not win.

| Rank | d | Tp | Iterations | Weighted gap | Medium TWT mean (worst) | Large TWT mean (worst) | Slowest large run |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 | 6 | 0.4 | 2000 | 91.43% | 58 (58) | 4198 (4334) | 30.6 s |
| 2 | 6 | 0.8 | 2000 | 91.42% | 58 (58) | 4205 (4358) | 30.2 s |
| 3 | 6 | 0.2 | 2000 | 91.41% | 58 (58) | 4207 (4334) | 33.7 s |
| **4** | **6** | **0.8** | **1000** | **91.41%** | **58 (58)** | **4211 (4358)** | **15.5 s** |
| 5 | 4 | 0.8 | 2000 | 91.35% | 58 (58) | 4242 (4329) | 27.3 s |

Rule to beat for reference: small 1417, medium 2371, large 23015. Runtimes are from John's
laptop (Intel i5-1135G7).

**Why rank 4 and not rank 1.** Ranks 1 to 4 are the only settings within 1% of the best mean
weighted tardiness on both medium and large. Their large means differ by at most 13 weighted
minutes, while results for one setting vary by about 80 between seeds, so the differences are
noise. Among tied settings we prefer the faster and simpler one: rank 4 needs half the
iterations and half the time. Going from 1000 to 2000 iterations lowered the large mean by only
6 for this setting, and medium does not change after 500 iterations. Estimated time on a
60-job instance is about 6 s (at most about 15 s), far under the 10-minute limit. The risk: its
worst large seed (4358) is the highest of the tied group, and the held-out case is a single run
with one seed.

**Seed.** The default seed 522 was fixed before tuning and is not one of the tuning seeds (1 to
5). We did not choose the seed by looking at results, which would overfit to the development
instances. With the default settings, `pixi run solve` gives weighted tardiness 233, 21, 58, and
4246 on hand_checkable, small, medium, and large, all confirmed by the checker.

## Stress test

**Uncertain input.** Processing times. Each planned time in development_medium is multiplied by
an independent lognormal factor with mean 1 and coefficient of variation 0.2 (σ² = ln(1 + 0.2²),
μ = −σ²/2). Factors are drawn with `numpy.random.default_rng(52206)`, one row of 360 factors per
scenario, in the row order of `processing_times.csv`. The seed 52206 ("OM 522, option 6") was fixed
before any scenario was generated.

**Scenarios are saved first.** `pixi run stress` writes all 30 scenarios to
`results/stress/scenarios/scenario_01` to `scenario_30` before any method runs. Each one is a full
copy of development_medium with its realized `processing_times.csv`, so the checker reads it like
any instance. Realized times are kept at full precision and never rounded. Because they have
decimals, each scenario's `schema.json` declares processing_time as `number` instead of `integer`;
every other file is copied unchanged. `manifest.json` records the seed and distribution (sample
mean of all 10,800 factors 0.9997, sample CV 0.1994) and a SHA-256 of every scenario file. Later
runs check those hashes and reuse the saved files instead of redrawing them, so a teammate's
computer reads exactly the same scenarios (line endings are normalized before hashing, since git
may check files out with CRLF on Windows).

**Execution rule (from the brief).** Each method's plan comes from `pixi run solve
data/development_medium ... --method rule|ig` with default settings. Under every scenario the
sequence is kept exactly, and each operation starts at the later of the job's completion at the
previous stage (its release at stage 1) and the stage's completion of the previous job. Every
executed schedule is checked with `pixi run check --report`, and every number below comes from
those reports. Mean and 90th percentile are taken across all 30 scenarios (numpy's default linear
interpolation for the percentile); a scenario whose executed schedule broke a hard constraint
would be counted in the infeasible column and drawn hollow in the plot.

| Method | Infeasible scenarios | TWT on exact data | TWT mean | TWT P90 | Waiting on exact data | Waiting mean | Waiting P90 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rule to beat (EDD) | 0 of 30 | 2371 | 3277.0 | 4371.9 | 2040 | 2375.5 | 2764.5 |
| Iterated Greedy | 0 of 30 | 58 | 271.4 | 400.3 | 862 | 1279.2 | 1429.4 |

Iterated Greedy has lower weighted tardiness and lower waiting than the rule in all 30 scenarios.
Neither plan breaks a hard constraint. That is expected here: option 6 has no hard time windows
(due dates are soft), and the execution rule only starts an operation when it is allowed. The
checker confirms feasibility; a separate test (`tests/test_stress.py`) confirms that every
operation starts exactly at the earliest time the realized data allow. Both measures rise above
their exact-data values on average, likely because a delay on one operation pushes back the jobs
behind it, while an early finish often just waits for the machine. Per-scenario results are in
`results/stress/stress_per_scenario.csv` and `results/stress/stress_per_scenario.png`. The two
plans are in `results/stress/plans/`. Executed decisions and their check reports
(`results/stress/executed/`, about 6 MB) are regenerated by the command and not committed.

**Higher variability (CV 0.4).** `pixi run stress --cv 0.4` uses the same seed, so each scenario
draws the same underlying random numbers and only the spread changes. Results are in
`results/stress_cv0.4/`.

| Method | CV | Infeasible | TWT mean | TWT P90 | Waiting mean | Waiting P90 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rule to beat (EDD) | 0.2 | 0 of 30 | 3277.0 | 4371.9 | 2375.5 | 2764.5 |
| Rule to beat (EDD) | 0.4 | 0 of 30 | 5370.9 | 8103.3 | 3107.2 | 3853.7 |
| Iterated Greedy | 0.2 | 0 of 30 | 271.4 | 400.3 | 1279.2 | 1429.4 |
| Iterated Greedy | 0.4 | 0 of 30 | 1482.0 | 2546.3 | 2208.8 | 2777.6 |

Iterated Greedy still has lower weighted tardiness and waiting than the rule in all 30 scenarios
at CV 0.4, but its edge in mean weighted tardiness shrinks from 92% to 72%, and in mean waiting
from 46% to 29%. A likely reason is that its plan was fitted tightly to the exact data, leaving
less slack to absorb delays; we have not tested that explanation.

## Iterated Greedy notes

Speed tool: Iterated Greedy uses numba (`src/flowshop/fast_eval.py`) only to make schedule evaluation fast. It is a general-purpose compiler, not a scheduling solver, and its logic matches the plain-Python reference `src/flowshop/schedule.py`. `tests/test_fast_eval.py` checks that both give exactly the same start times, completions, and weighted tardiness on hand_checkable and all three development instances, and every decision.json is written from `schedule.py`.

Assumption (temperature scaling): Ruiz and Stützle (2007) set the acceptance temperature to T = Tp × (sum of processing times) / (n × m × 10). That formula was built for makespan, so it is measured in minutes. Our objective is weighted tardiness, measured in weighted minutes, so we multiply it by the average job weight: T = Tp × (average weight) × (sum of processing times) / (n × m × 10). This scaling is our own adaptation, not from the paper, and Tp is included in the tuning grid.

Other Iterated Greedy adaptations and limitations:
- NEH order: the original NEH inserts jobs by decreasing total processing time, a makespan idea. We insert them in EDD order because due dates drive tardiness. The search then starts from the NEH sequence after local search, as in the paper, and the EDD sequence only competes for best so far, so the result is never worse than the rule to beat.
- Tp = 0 gives a temperature of 0, which accepts only strict improvements (equal sequences are not accepted). Tp = 0 is not used by default or in tuning.
- The time limit is a safety cap only, checked before each iteration. The initial NEH and local search are not covered by it. Iterations, not time, are the stopping rule.
- Cross-platform reproducibility: acceptance compares a random number to exp(...), and exp can differ in the last digit between Windows and Mac math libraries. A run could take a different path only if a comparison lands exactly on such a value, which is very unlikely. To confirm, run `pixi run solve` on a supplied instance on both machines and compare decision.json.
- On data with decimal values, the fast evaluator and schedule.py add tardiness in a different job order, so totals can differ in the last digits. Search comparisons use a relative tolerance of 1e-9, and the reported measures always come from schedule.py.
