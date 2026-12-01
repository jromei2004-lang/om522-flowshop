"""Stress test of fixed plans: pixi run stress [--cv 0.4] [--regenerate]

Guide Section 2.7 and the option 6 brief ("Stress test"). The uncertain input is
processing times. Each one is multiplied by an independent lognormal factor with mean 1
and coefficient of variation 0.2 (--cv changes it; results then go to
results/stress_cv<CV>/ so the main results are never overwritten).

Saved scenarios are reused, not redrawn: manifest.json stores a SHA-256 of every scenario
file, and a run verifies them before using them. --regenerate redraws from the seed.

Statistics are taken across all scenarios. A scenario whose executed schedule breaks a
hard constraint is counted in infeasible_scenarios and drawn hollow in the plot.

Steps, in this order:
  1. Generate every scenario from the fixed seed and save it to
     results/stress/scenarios/scenario_XX/ BEFORE any method runs. Each scenario is a full
     copy of development_medium (jobs.csv, stages.csv, schema.json, instance.json) with its
     realized processing_times.csv, so the checker can read it like any instance.
  2. Get each method's deterministic plan on development_medium through
     pixi run solve --method <m> (default settings), and check it on the real data.
  3. Execute each plan under every scenario with the brief's fixed-plan rule: keep the
     planned sequence and start every operation as early as the realized times allow,
     i.e. at the later of the job's completion at the previous stage (its release at the
     first stage) and the stage's completion of the previous job in the sequence.
  4. Check every executed schedule with pixi run check --report.
  5. Report, for each method, the mean and 90th percentile of total weighted tardiness and
     total waiting, the number of scenarios that break a hard constraint, and a plot.

Every measure reported comes from the checker's reports, never from the executor.

Realized times keep full precision (never rounded): rounding would change the
distribution and could produce a zero time. Because the times have decimals, each
scenario's schema.json declares processing_time as "number" instead of "integer".
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np

from flowshop import plots
from flowshop.compare import pixi
from flowshop.decision import build_decision, write_decision
from flowshop.loader import load_instance
from flowshop.schedule import build_schedule

SEED = 52206          # "OM 522, option 6"; fixed before any scenario was generated or looked at
N_SCENARIOS = 30
CV = 0.2              # coefficient of variation of the factor
INSTANCE = "development_medium"
METHODS = ["rule", "ig"]
COPIED_FILES = ["jobs.csv", "stages.csv", "instance.json"]
TIMES = "processing_times.csv"
MANIFEST = "manifest.json"
PERCENTILE = 90

PER_SCENARIO_COLUMNS = ["method", "scenario", "feasible", "violations",
                        "total_weighted_tardiness", "total_waiting", "makespan"]
SUMMARY_COLUMNS = ["method", "scenarios", "infeasible_scenarios",
                   "plan_total_weighted_tardiness", "mean_total_weighted_tardiness",
                   "p90_total_weighted_tardiness", "max_total_weighted_tardiness",
                   "plan_total_waiting", "mean_total_waiting", "p90_total_waiting",
                   "max_total_waiting"]


def lognormal_parameters(cv: float = CV) -> tuple[float, float]:
    """(mu, sigma) of the underlying normal so the lognormal factor has mean 1 and the given CV.

    For a lognormal, mean = exp(mu + sigma^2/2) and CV^2 = exp(sigma^2) - 1. So
    sigma^2 = ln(1 + CV^2), and mean 1 needs mu = -sigma^2/2.
    """
    sigma2 = math.log(1 + cv * cv)
    return -sigma2 / 2, math.sqrt(sigma2)


def default_out_dir(cv: float) -> Path:
    """results/stress for the default CV; results/stress_cv0.4 etc. for any other, so a
    sensitivity run never overwrites the main results."""
    base = Path("results")
    return base / "stress" if cv == CV else base / f"stress_cv{cv:g}"


def scenario_name(k: int) -> str:
    return f"scenario_{k:02d}"


def _read_rows(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        return header, [row for row in reader if row]


def generate_scenarios(instance_dir: Path, out_dir: Path, n: int = N_SCENARIOS,
                       seed: int = SEED, cv: float = CV) -> list[Path]:
    """Write n scenario directories under out_dir and return their paths.

    One generator, seeded once, draws an (n x rows) array of factors: row k is scenario
    k+1, column i is line i of processing_times.csv in file order. The same seed always
    gives the same files.
    """
    instance_dir, out_dir = Path(instance_dir), Path(out_dir)
    header, rows = _read_rows(instance_dir / TIMES)
    col = header.index("processing_time")
    base = np.array([float(r[col]) for r in rows])
    mu, sigma = lognormal_parameters(cv)
    factors = np.random.default_rng(seed).lognormal(mean=mu, sigma=sigma, size=(n, len(rows)))

    with (instance_dir / "schema.json").open(encoding="utf-8") as f:
        schema = json.load(f)
    for column in schema["files"][TIMES]["columns"]:
        if column["name"] == "processing_time":
            column["type"] = "number"  # realized times have decimals

    if out_dir.exists():
        shutil.rmtree(out_dir)  # never mix old and new scenarios
    paths = []
    for k in range(n):
        d = out_dir / scenario_name(k + 1)
        d.mkdir(parents=True)
        for name in COPIED_FILES:
            shutil.copyfile(instance_dir / name, d / name)
        with (d / "schema.json").open("w", encoding="utf-8", newline="\n") as f:
            json.dump(schema, f, indent=2)
            f.write("\n")
        realized = base * factors[k]
        with (d / TIMES).open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(header)
            for row, value in zip(rows, realized):
                out = list(row)
                out[col] = repr(float(value))  # shortest text that reads back as the exact float
                writer.writerow(out)
        with (d / "scenario.json").open("w", encoding="utf-8", newline="\n") as f:
            json.dump({"scenario": k + 1, "source_instance": instance_dir.name, "seed": seed,
                       "uncertain_input": "processing_time",
                       "factor": f"independent lognormal, mean 1, CV {cv}",
                       "mu": mu, "sigma": sigma}, f, indent=2)
            f.write("\n")
        paths.append(d)

    with (out_dir / MANIFEST).open("w", encoding="utf-8", newline="\n") as f:
        json.dump({
            "source_instance": instance_dir.name, "scenarios": n, "seed": seed, "cv": cv,
            "generator": "numpy.random.default_rng(seed).lognormal(mu, sigma, size=(scenarios, rows))",
            "uncertain_input": "processing_time (each row of processing_times.csv, in file order)",
            "factor": f"independent lognormal, mean 1, CV {cv}", "mu": mu, "sigma": sigma,
            "realized_time": "planned processing_time x factor, full precision, never rounded",
            "factor_sample_mean": float(factors.mean()),
            "factor_sample_cv": float(factors.std() / factors.mean()),
            "factor_min": float(factors.min()), "factor_max": float(factors.max()),
            "sha256": file_hashes(out_dir, n),
        }, f, indent=2)
        f.write("\n")
    return paths


def file_hashes(out_dir: Path, n: int) -> dict[str, str]:
    """SHA-256 of every file in every scenario, keyed by its path relative to out_dir.

    Line endings are normalized to LF first: .gitattributes (* text=auto) lets git check
    files out with CRLF on Windows, which changes bytes but not content."""
    hashes = {}
    for k in range(1, n + 1):
        d = Path(out_dir) / scenario_name(k)
        for path in sorted(d.iterdir()):
            content = path.read_bytes().replace(b"\r\n", b"\n")
            hashes[f"{d.name}/{path.name}"] = hashlib.sha256(content).hexdigest()
    return hashes


def prepare_scenarios(instance_dir: Path, out_dir: Path, n: int = N_SCENARIOS, seed: int = SEED,
                      cv: float = CV, regenerate: bool = False) -> tuple[list[Path], str]:
    """Use the saved scenarios when they match the request, else generate them.

    Saved scenarios are reused, not rewritten, so a run on another computer reads the same
    files instead of redrawing them (exp() can differ in the last digit between platforms).
    Before reuse, every file's SHA-256 must match manifest.json. A saved set made with other
    settings, or files that fail the hash check, stop the run unless regenerate is True.
    Returns (scenario directories, "reused" or "generated").
    """
    out_dir = Path(out_dir)
    manifest_path = out_dir / MANIFEST
    if manifest_path.is_file() and not regenerate:
        with manifest_path.open(encoding="utf-8") as f:
            manifest = json.load(f)
        wanted = {"source_instance": Path(instance_dir).name, "scenarios": n, "seed": seed, "cv": cv}
        found = {key: manifest.get(key) for key in wanted}
        if found != wanted:
            raise ScenarioError(f"{manifest_path} was made with {found}, not {wanted}. "
                                "Use --regenerate to replace the saved scenarios.")
        try:
            actual = file_hashes(out_dir, n)
        except FileNotFoundError as err:
            raise ScenarioError(f"a saved scenario is missing ({err}). Use --regenerate.") from None
        changed = sorted(p for p in set(actual) | set(manifest.get("sha256", {}))
                         if actual.get(p) != manifest.get("sha256", {}).get(p))
        if changed:
            raise ScenarioError(f"saved scenario files differ from {manifest_path}: {', '.join(changed[:5])}"
                                f"{' ...' if len(changed) > 5 else ''}. Use --regenerate.")
        return [out_dir / scenario_name(k) for k in range(1, n + 1)], "reused"
    return generate_scenarios(instance_dir, out_dir, n, seed, cv), "generated"


class ScenarioError(Exception):
    """The saved scenarios do not match the request or their manifest."""


def read_sequence(decision_path: Path) -> list[str]:
    with Path(decision_path).open(encoding="utf-8") as f:
        return list(json.load(f)["sequence"])


def execute_plan(sequence: list[str], scenario_dir: Path) -> dict:
    """Fixed-plan execution: the planned sequence, every operation as early as the
    realized times allow. This is the same timing the brief gives for the rule to beat,
    so build_schedule applies it; only the processing times differ."""
    instance = load_instance(scenario_dir)
    if sorted(sequence) != sorted(instance.jobs):
        raise ValueError(f"plan's jobs do not match {scenario_dir}")
    return build_decision(instance, sequence, build_schedule(instance, sequence))


def check(instance_dir: Path, decision: Path, report: Path) -> dict:
    """pixi run check with --report; returns the report. Raises if the checker gave no result."""
    report.unlink(missing_ok=True)
    proc = pixi("check", str(instance_dir), str(decision), "--report", str(report))
    if proc.returncode not in (0, 1) or not report.is_file():
        raise RuntimeError(f"pixi run check {instance_dir} {decision} exited {proc.returncode}:\n"
                           f"{proc.stdout}{proc.stderr}")
    with report.open(encoding="utf-8") as f:
        result = json.load(f)
    if result["feasible"] != (proc.returncode == 0):
        raise RuntimeError(f"pixi run check exited {proc.returncode} but its report says "
                           f"feasible={result['feasible']} for {decision}")
    return result


def percentile(values: list[float], q: float = PERCENTILE) -> float:
    """numpy's default (linear interpolation between order statistics)."""
    return float(np.percentile(np.asarray(values, dtype=float), q))


def summarize(method: str, rows: list[dict], plan_measures: dict) -> dict:
    """Mean, P90, and max across ALL scenarios (guide 2.7: "across the 30 scenarios"),
    with the number of scenarios whose executed schedule breaks a hard constraint reported
    beside them. The plot uses the same rule and draws infeasible scenarios hollow."""
    out = {"method": method, "scenarios": len(rows),
           "infeasible_scenarios": sum(not r["feasible"] for r in rows)}
    for key in ("total_weighted_tardiness", "total_waiting"):
        values = [r[key] for r in rows]
        out[f"plan_{key}"] = plan_measures[key]
        out[f"mean_{key}"] = float(np.mean(values))
        out[f"p90_{key}"] = percentile(values)
        out[f"max_{key}"] = max(values)
    return out


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stress", description="Stress test of both methods' fixed plans")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="default results/stress at CV 0.2, results/stress_cv<CV> otherwise")
    parser.add_argument("--scenarios", type=int, default=N_SCENARIOS)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--cv", type=float, default=CV,
                        help=f"coefficient of variation of the lognormal factor (default {CV})")
    parser.add_argument("--methods", nargs="+", default=METHODS, choices=METHODS)
    parser.add_argument("--regenerate", action="store_true",
                        help="redraw the scenarios from the seed even if saved ones exist")
    args = parser.parse_args(argv)
    if args.scenarios < 1:
        parser.error("need at least one scenario")
    if not (args.cv > 0 and math.isfinite(args.cv)):
        parser.error("--cv must be a positive number")

    instance_dir = args.data_dir / INSTANCE
    out = args.out_dir or default_out_dir(args.cv)
    out.mkdir(parents=True, exist_ok=True)

    # 1. Scenarios first, before any method runs: saved ones are verified and reused.
    try:
        scenario_dirs, how = prepare_scenarios(instance_dir, out / "scenarios", args.scenarios,
                                               args.seed, args.cv, regenerate=args.regenerate)
    except ScenarioError as err:
        print(f"Stress test stopped: {err}", file=sys.stderr)
        return 1
    with (out / "scenarios" / MANIFEST).open(encoding="utf-8") as f:
        manifest = json.load(f)
    verb = "Generated and saved" if how == "generated" else "Reused saved (SHA-256 verified)"
    print(f"{verb} {len(scenario_dirs)} scenarios in {out / 'scenarios'} (seed {args.seed}; "
          f"factor sample mean {manifest['factor_sample_mean']:.4f}, CV {manifest['factor_sample_cv']:.4f})")

    per_scenario, summaries, plan_values = [], [], {}
    for method in args.methods:
        # 2. The method's deterministic plan, from the same command the instructor runs.
        plan_dir = out / "plans" / method
        solved = pixi("solve", str(instance_dir), str(plan_dir), "--method", method)
        decision = plan_dir / "decision.json"
        if solved.returncode != 0 or not decision.is_file():
            print(f"{method}: solve exited {solved.returncode} without a decision.json\n{solved.stderr}",
                  file=sys.stderr)
            return 1
        plan_report = check(instance_dir, decision, plan_dir / "check_report.json")
        if not plan_report["feasible"]:
            print(f"{method}: the deterministic plan fails the checker; stopping.", file=sys.stderr)
            return 1
        plan_values[method] = plan_report["measures"]
        sequence = read_sequence(decision)
        print(f"{method}: plan checked on {INSTANCE} (TWT {plots.fmt(plan_report['measures']['total_weighted_tardiness'])}, "
              f"waiting {plots.fmt(plan_report['measures']['total_waiting'])})")

        # 3 and 4. Execute under every scenario, then check.
        rows = []
        for k, scen in enumerate(scenario_dirs, 1):
            run_dir = out / "executed" / method / scen.name
            run_dir.mkdir(parents=True, exist_ok=True)
            write_decision(run_dir / "decision.json", execute_plan(sequence, scen))
            report = check(scen, run_dir / "decision.json", run_dir / "check_report.json")
            if report["sequence"] != sequence:
                raise RuntimeError(f"{method} {scen.name}: executed sequence differs from the plan")
            measures = report["measures"] if report["feasible"] else report["diagnostic_measures"]
            if measures is None:  # the executor always writes every operation, so this is a bug
                raise RuntimeError(f"{method} {scen.name}: executed schedule is incomplete; "
                                   f"see {run_dir / 'check_report.json'}")
            if not report["feasible"]:
                print(f"WARNING {method} {scen.name}: executed schedule breaks "
                      f"{len(report['violations'])} constraint(s); counted as infeasible", file=sys.stderr)
            rows.append({"method": method, "scenario": k, "feasible": report["feasible"],
                         "violations": len(report["violations"]),
                         "total_weighted_tardiness": measures["total_weighted_tardiness"],
                         "total_waiting": measures["total_waiting"],
                         "makespan": measures["makespan"]})
        print(f"{method}: executed and checked under {len(rows)} scenarios")
        per_scenario += rows
        summaries.append(summarize(method, rows, plan_report["measures"]))

    # 5. Results.
    write_csv(out / "stress_per_scenario.csv", PER_SCENARIO_COLUMNS, per_scenario)
    write_csv(out / "stress_summary.csv", SUMMARY_COLUMNS, summaries)
    plots.save_stress(per_scenario, args.methods, plan_values, out / "stress_per_scenario.png", args.cv)
    print(f"Wrote {out / 'stress_per_scenario.csv'}, {out / 'stress_summary.csv'}, "
          f"{out / 'stress_per_scenario.png'}")

    print(f"\nStress test on {INSTANCE}: {args.scenarios} scenarios, seed {args.seed}, "
          f"processing times x lognormal(mean 1, CV {args.cv:g}); measures from the checker")
    print(f"{'method':<6} {'infeasible':>10} {'TWT plan':>10} {'TWT mean':>10} {'TWT p90':>10} "
          f"{'wait plan':>10} {'wait mean':>10} {'wait p90':>10}")
    for s in summaries:
        print(f"{s['method']:<6} {s['infeasible_scenarios']:>10} "
              f"{s['plan_total_weighted_tardiness']:>10.1f} {s['mean_total_weighted_tardiness']:>10.1f} "
              f"{s['p90_total_weighted_tardiness']:>10.1f} {s['plan_total_waiting']:>10.1f} "
              f"{s['mean_total_waiting']:>10.1f} {s['p90_total_waiting']:>10.1f}")
    if set(args.methods) == {"rule", "ig"}:
        by = {(r["method"], r["scenario"]): r for r in per_scenario}
        for key, label in (("total_weighted_tardiness", "weighted tardiness"), ("total_waiting", "waiting")):
            wins = sum(by[("ig", k)][key] < by[("rule", k)][key] for k in range(1, args.scenarios + 1))
            print(f"Iterated Greedy has lower {label} than the rule in {wins} of {args.scenarios} scenarios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
