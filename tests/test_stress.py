"""Tests for pixi run stress (guide Section 2.7, brief "Stress test")."""

import csv
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pytest

from flowshop import checker, rule_to_beat, stress
from flowshop.loader import load_instance

ROOT = Path(__file__).resolve().parent.parent
MEDIUM = ROOT / "data" / "development_medium"

needs_pixi = pytest.mark.skipif(shutil.which("pixi") is None, reason="pixi is not on PATH")


def test_lognormal_parameters_give_mean_one_and_cv():
    mu, sigma = stress.lognormal_parameters(0.2)
    assert math.exp(mu + sigma**2 / 2) == pytest.approx(1, abs=1e-12)
    assert math.sqrt(math.exp(sigma**2) - 1) == pytest.approx(0.2, abs=1e-12)
    draws = np.random.default_rng(0).lognormal(mu, sigma, 1_000_000)
    assert draws.mean() == pytest.approx(1, abs=0.002)
    assert draws.std() / draws.mean() == pytest.approx(0.2, abs=0.002)


def test_cv_option_changes_spread():
    mu, sigma = stress.lognormal_parameters(0.4)
    assert math.exp(mu + sigma**2 / 2) == pytest.approx(1, abs=1e-12)
    assert math.sqrt(math.exp(sigma**2) - 1) == pytest.approx(0.4, abs=1e-12)
    assert stress.default_out_dir(0.2) == Path("results") / "stress"
    assert stress.default_out_dir(0.4) == Path("results") / "stress_cv0.4"


def test_scenarios_are_full_instances_and_reproducible(tmp_path):
    original = {p.name: p.read_bytes() for p in MEDIUM.iterdir()}
    first = stress.generate_scenarios(MEDIUM, tmp_path / "a", n=3)
    second = stress.generate_scenarios(MEDIUM, tmp_path / "b", n=3)
    base = load_instance(MEDIUM)
    for a, b in zip(first, second):
        for name in ("jobs.csv", "stages.csv", "schema.json", "instance.json", "processing_times.csv"):
            assert (a / name).read_bytes() == (b / name).read_bytes()  # same seed, same files
        for name in ("jobs.csv", "stages.csv", "instance.json"):
            assert (a / name).read_bytes() == (MEDIUM / name).read_bytes()
        scen = load_instance(a)  # passes all four input checks
        assert scen.jobs == base.jobs and scen.stages == base.stages
        assert scen.processing_time.keys() == base.processing_time.keys()
        assert all(v > 0 for v in scen.processing_time.values())
        assert scen.processing_time != base.processing_time
    # Different scenarios differ, and the original data is untouched.
    assert (first[0] / "processing_times.csv").read_bytes() != (first[1] / "processing_times.csv").read_bytes()
    assert {p.name: p.read_bytes() for p in MEDIUM.iterdir()} == original
    # A different seed gives different realizations.
    other = stress.generate_scenarios(MEDIUM, tmp_path / "c", n=1, seed=stress.SEED + 1)
    assert (other[0] / "processing_times.csv").read_bytes() != (first[0] / "processing_times.csv").read_bytes()


def test_realized_times_are_exact_products_of_factors(tmp_path):
    """The file holds base time x factor at full precision, with the factors drawn in file order."""
    (scen,) = stress.generate_scenarios(MEDIUM, tmp_path, n=1)
    mu, sigma = stress.lognormal_parameters()
    with (MEDIUM / "processing_times.csv").open(encoding="utf-8") as f:
        base = [float(r["processing_time"]) for r in csv.DictReader(f)]
    factors = np.random.default_rng(stress.SEED).lognormal(mu, sigma, size=(1, len(base)))[0]
    with (scen / "processing_times.csv").open(encoding="utf-8") as f:
        realized = [float(r["processing_time"]) for r in csv.DictReader(f)]
    assert realized == [b * x for b, x in zip(base, factors)]  # exact, not rounded


def test_saved_scenarios_are_reused_and_verified(tmp_path):
    out = tmp_path / "scenarios"
    _, how = stress.prepare_scenarios(MEDIUM, out, n=2)
    assert how == "generated"
    before = (out / "scenario_01" / "processing_times.csv").read_bytes()
    _, how = stress.prepare_scenarios(MEDIUM, out, n=2)
    assert how == "reused"
    # A CRLF checkout (git on Windows) changes bytes but not content: still verified.
    path = out / "scenario_01" / "processing_times.csv"
    path.write_bytes(before.replace(b"\n", b"\r\n"))
    assert stress.prepare_scenarios(MEDIUM, out, n=2)[1] == "reused"
    # An edited file, or a request with other settings, stops the run.
    path.write_bytes(before.replace(b",", b";", 1))
    with pytest.raises(stress.ScenarioError, match="differ"):
        stress.prepare_scenarios(MEDIUM, out, n=2)
    with pytest.raises(stress.ScenarioError, match="--regenerate"):
        stress.prepare_scenarios(MEDIUM, out, n=2, cv=0.4)
    # --regenerate redraws the same files from the seed.
    assert stress.prepare_scenarios(MEDIUM, out, n=2, regenerate=True)[1] == "generated"
    assert path.read_bytes() == before


def test_executed_operations_start_as_early_as_allowed(tmp_path):
    """Independent of the executor: rebuild every earliest start from the checker's own
    reading of the scenario and compare it with the executed schedule."""
    (scen,) = stress.generate_scenarios(MEDIUM, tmp_path, n=1)
    sequence, _ = rule_to_beat.solve(load_instance(MEDIUM))
    decision = stress.execute_plan(sequence, scen)
    jobs, stages, p = checker.read_input(scen)
    times = {(e["job_id"], e["stage_id"]): (e["start"], e["completion"]) for e in decision["schedule"]}
    for i, job in enumerate(sequence):
        for s, stage in enumerate(stages):
            job_ready = jobs[job][0] if s == 0 else times[(job, stages[s - 1])][1]
            machine_free = times[(sequence[i - 1], stage)][1] if i > 0 else -math.inf
            assert times[(job, stage)][0] == max(job_ready, machine_free)
            assert times[(job, stage)][1] == times[(job, stage)][0] + p[(job, stage)]


def test_execution_with_exact_times_reproduces_the_plan():
    """Executing the rule's plan on the exact data gives the plan itself (TWT 2371)."""
    sequence, _ = rule_to_beat.solve(load_instance(MEDIUM))
    decision = stress.execute_plan(sequence, MEDIUM)
    jobs, stages, p = checker.read_input(MEDIUM)
    result = checker.check_decision(jobs, stages, p, decision)
    assert result.feasible
    assert result.measures["total_weighted_tardiness"] == 2371


def test_executed_schedule_keeps_sequence_and_passes_checker(tmp_path):
    (scen,) = stress.generate_scenarios(MEDIUM, tmp_path, n=1)
    sequence, _ = rule_to_beat.solve(load_instance(MEDIUM))
    decision = stress.execute_plan(sequence, scen)
    assert decision["sequence"] == sequence
    jobs, stages, p = checker.read_input(scen)
    result = checker.check_decision(jobs, stages, p, decision)
    assert result.feasible, [str(v) for v in result.violations]
    # Starts as early as allowed: the first job starts stage 1 at its release.
    first = decision["schedule"][0]
    assert first["start"] == jobs[sequence[0]][0]


def test_percentile_and_summary():
    assert stress.percentile(list(range(1, 11))) == pytest.approx(9.1)  # numpy linear interpolation
    rows = [{"feasible": f, "total_weighted_tardiness": v, "total_waiting": 2 * v}
            for v, f in ((1, True), (2, True), (3, False))]
    s = stress.summarize("rule", rows, {"total_weighted_tardiness": 0, "total_waiting": 0})
    # Infeasible scenarios are counted, and statistics stay across all scenarios.
    assert s["infeasible_scenarios"] == 1
    assert s["mean_total_weighted_tardiness"] == 2 and s["mean_total_waiting"] == 4
    assert s["p90_total_weighted_tardiness"] == pytest.approx(2.8)


@needs_pixi
def test_stress_end_to_end(tmp_path):
    out = tmp_path / "stress"
    args = ["--data-dir", str(ROOT / "data"), "--out-dir", str(out), "--scenarios", "3", "--methods", "rule"]
    assert stress.main(args) == 0
    assert stress.main(args) == 0  # second run reuses the verified scenarios
    manifest = json.loads((out / "scenarios" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["seed"] == stress.SEED and manifest["scenarios"] == 3
    with (out / "stress_per_scenario.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["scenario"] for r in rows] == ["1", "2", "3"]
    assert all(r["feasible"] == "True" and r["violations"] == "0" for r in rows)
    with (out / "stress_summary.csv").open(encoding="utf-8") as f:
        (summary,) = list(csv.DictReader(f))
    assert float(summary["plan_total_weighted_tardiness"]) == 2371
    values = [float(r["total_weighted_tardiness"]) for r in rows]
    assert float(summary["mean_total_weighted_tardiness"]) == pytest.approx(np.mean(values))
    # Measures come from the checker's report for each executed schedule.
    report = json.loads((out / "executed" / "rule" / "scenario_01" / "check_report.json").read_text(encoding="utf-8"))
    assert report["measures"]["total_weighted_tardiness"] == values[0]
    assert (out / "stress_per_scenario.png").stat().st_size > 0
