"""One-page results report: pixi run report

Reads results/comparison.csv, results/stress/, and results/stress_cv0.4/ and writes one
self-contained results/report.html (CSS inline, charts embedded as base64 PNG, no
internet needed). Sections: the decision, the deterministic comparison, the stress test
at both coefficients of variation, and the recommendation John and James wrote, whose
numbers are generated from the results and whose word claims are checked against them.

Every number in the report is read from those results files at run time; none is typed
into this module. Sentences that compare methods or describe a trend choose their wording
from the data (for example "lower on 3 of 4 instances"), so the text cannot go stale when
the results change. The charts are the PNGs that pixi run compare and pixi run stress
already wrote, so the report shows exactly the submitted figures.

The output has no timestamp, so the same results files always give the same report.
"""

from __future__ import annotations

import argparse
import base64
import csv
import html
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

INSTANCE_LABELS = {
    "hand_checkable": "Hand-checkable",
    "development_small": "Small",
    "development_medium": "Medium",
    "development_large": "Large",
}
METHOD_LABELS = {"rule": "Rule to beat (EDD)", "ig": "Iterated Greedy"}
METHOD_CLASS = {"rule": "m-rule", "ig": "m-ig"}
STRESS_DIRS = ["stress", "stress_cv0.4"]


class ReportError(Exception):
    """A results file the report needs is missing or unreadable."""


# ---------- reading ----------

def _need(path: Path, command: str) -> Path:
    if not path.is_file():
        raise ReportError(f"{path}: file not found. Run `{command}` first.")
    return path


def read_csv(path: Path, command: str) -> list[dict]:
    # utf-8-sig: tolerate the byte-order mark Excel adds, like the rest of the repo.
    with _need(path, command).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def number(row: dict, key: str, file: str) -> float:
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError):
        raise ReportError(f"{file}, column {key}: value {row.get(key)!r} is missing or not a number "
                          f"(row {row.get('method', '')} {row.get('instance', '')}).") from None


def read_json(path: Path, command: str) -> dict:
    with _need(path, command).open(encoding="utf-8") as f:
        return json.load(f)


def image_data_uri(path: Path, command: str) -> str:
    data = _need(path, command).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def load_comparison(results: Path) -> list[dict]:
    rows = read_csv(results / "comparison.csv", "pixi run compare")
    for r in rows:
        if r["feasible"] != "True":
            raise ReportError(f"comparison.csv: {r['method']} on {r['instance']} is not feasible; "
                              "the report only compares decisions that passed the checker.")
        for key in ("total_weighted_tardiness", "total_waiting", "makespan", "runtime_s", "jobs", "stages"):
            r[key] = number(r, key, "comparison.csv")
        r["jobs"], r["stages"] = int(r["jobs"]), int(r["stages"])
    return rows


def load_stress(results: Path, name: str) -> dict:
    d = results / name
    cmd = "pixi run stress" if name == "stress" else "pixi run stress --cv " + name.removeprefix("stress_cv")
    manifest = read_json(d / "scenarios" / "manifest.json", cmd)
    summary = {r["method"]: r for r in read_csv(d / "stress_summary.csv", cmd)}
    per = read_csv(d / "stress_per_scenario.csv", cmd)
    for r in summary.values():
        for k in list(r):
            if k != "method":
                r[k] = number(r, k, f"{name}/stress_summary.csv")
    for r in per:
        for k in ("scenario", "total_weighted_tardiness", "total_waiting"):
            r[k] = number(r, k, f"{name}/stress_per_scenario.csv")
        r["scenario"] = int(r["scenario"])
    if not {"rule", "ig"} <= set(summary):
        raise ReportError(f"{name}/stress_summary.csv: needs rows for both rule and ig")
    # Relative label only, so an absolute --results-dir never puts a machine path in the HTML.
    label = (Path(results.name) / name).as_posix()
    return {"dir": d, "label": label, "manifest": manifest, "summary": summary, "per": per,
            "plot": image_data_uri(d / "stress_per_scenario.png", cmd)}


# ---------- formatting ----------

def num(v: float, decimals: int = 1) -> str:
    """Whole numbers without decimals, others with `decimals`, thousands separated."""
    return f"{int(round(v)):,}" if float(v).is_integer() else f"{v:,.{decimals}f}"


def seconds(v: float) -> str:
    return f"{v:.6f} s" if v < 0.01 else f"{v:,.2f} s"


def pct(new: float, old: float) -> str:
    """Change from old to new in percent, e.g. -98%; '0%' when old is 0 and new is 0."""
    if old == 0:
        return "n/a" if new else "0%"
    change = (new - old) / old * 100
    return f"{'+' if change > 0 else '−' if change < 0 else ''}{abs(change):.0f}%"


def reduction(new: float, old: float) -> float:
    return (old - new) / old * 100 if old else 0.0


def esc(text: object) -> str:
    return html.escape(str(text))


def method_cell(method: str) -> str:
    return f'<span class="dot {METHOD_CLASS.get(method, "")}"></span>{esc(METHOD_LABELS.get(method, method))}'


def instance_label(row: dict) -> str:
    name = INSTANCE_LABELS.get(row["instance"], row["instance"])
    return f'{esc(name)}<span class="sub">{row["jobs"]} jobs · {row["stages"]} stages</span>'


def _direction(values: list[float]) -> str:
    if all(b > a for a, b in zip(values, values[1:])):
        return "up"
    if all(b < a for a, b in zip(values, values[1:])):
        return "down"
    return "mixed"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ---------- sections ----------

def pairs_by_instance(rows: list[dict]) -> list[tuple[dict, dict]]:
    by = {(r["method"], r["instance"]): r for r in rows}
    instances = sorted({r["instance"] for r in rows}, key=lambda i: by.get(("rule", i), by.get(("ig", i)))["jobs"])
    missing = [i for i in instances if ("rule", i) not in by or ("ig", i) not in by]
    if missing:
        raise ReportError(f"comparison.csv: both methods are needed on every instance; missing for {missing}")
    return [(by[("rule", i)], by[("ig", i)]) for i in instances]


def size_paragraph(pairs: list[tuple[dict, dict]]) -> str:
    n = len(pairs)
    name = lambda r: f"{INSTANCE_LABELS.get(r['instance'], r['instance']).lower()} ({r['jobs']} jobs)"
    twt_wins = [ig for rule, ig in pairs if ig["total_weighted_tardiness"] < rule["total_weighted_tardiness"]]
    out = [f"Iterated Greedy's total weighted tardiness was lower than the rule's on {len(twt_wins)} of {n} "
           f"instances."]
    not_lower = [name(ig) for rule, ig in pairs if ig not in twt_wins]
    if not_lower:
        out.append(f"It was not lower on {_join(not_lower)}.")
    cuts = [f"{reduction(ig['total_weighted_tardiness'], rule['total_weighted_tardiness']):.0f}% on {name(ig)}"
            for rule, ig in pairs]
    out.append(f"The reduction was {_join(cuts)}.")

    gaps = [rule["total_weighted_tardiness"] - ig["total_weighted_tardiness"] for rule, ig in pairs]
    shares = [reduction(ig["total_weighted_tardiness"], rule["total_weighted_tardiness"]) for rule, ig in pairs]
    gap_dir, share_dir = _direction(gaps), _direction(shares)
    if gap_dir == "up":
        out.append(f"In weighted minutes the gap grew with every step in size, from {num(gaps[0])} to "
                   f"{num(gaps[-1])}.")
    else:
        out.append(f"In weighted minutes the gap did not grow steadily with size (from {num(gaps[0])} on the "
                   f"smallest instance to {num(gaps[-1])} on the largest).")
    if share_dir == "mixed":
        hi = max(range(n), key=lambda i: shares[i])
        lo = min(range(n), key=lambda i: shares[i])
        out.append(f"The percentage reduction did not move in one direction with size: it was largest on "
                   f"{name(pairs[hi][1])} and smallest on {name(pairs[lo][1])}.")
    else:
        out.append(f"The percentage reduction went {share_dir} with every step in size.")

    wait_lower = [(rule, ig) for rule, ig in pairs if ig["total_waiting"] < rule["total_waiting"]]
    out.append(f"Total waiting between stages was lower with Iterated Greedy on {len(wait_lower)} of {n} "
               f"instances.")
    higher = [f"{name(ig)}, at {num(ig['total_waiting'])} against {num(rule['total_waiting'])}"
              for rule, ig in pairs if ig["total_waiting"] > rule["total_waiting"]]
    if higher:
        out.append(f"It was higher on {_join(higher)}; the method minimizes weighted tardiness and only "
                   f"reports waiting, so this can happen.")

    ig_times = [ig["runtime_s"] for _, ig in pairs]
    rule_max = max(rule["runtime_s"] for rule, _ in pairs)
    trend = "rose with every step in size" if _direction(ig_times) == "up" else "did not rise steadily with size"
    out.append(f"Iterated Greedy's run time {trend}, from {seconds(ig_times[0])} to {seconds(ig_times[-1])}; "
               f"the rule never needed more than {seconds(rule_max)}.")
    stage_counts = sorted({ig["stages"] for _, ig in pairs})
    if len(stage_counts) > 1:
        fewer = [name(ig) for _, ig in pairs if ig["stages"] == stage_counts[0]]
        out.append(f"Size is not the only difference: {_join(fewer)} also "
                   f"{'has' if len(fewer) == 1 else 'have'} {stage_counts[0]} stages against "
                   f"{stage_counts[-1]} for the others.")
    out.append(f"These are {n} instances from one data set, so they show how the methods behaved on this data, "
               "not a rule that holds for every line or for the held-out case.")
    return " ".join(out)


def comparison_section(rows: list[dict], figure: str) -> str:
    pairs = pairs_by_instance(rows)
    body = []
    for rule, ig in pairs:
        for k, r in enumerate((rule, ig)):
            other = ig if r is rule else rule
            best_twt = r["total_weighted_tardiness"] <= other["total_weighted_tardiness"]
            best_wait = r["total_waiting"] <= other["total_waiting"]
            first = f'<td rowspan="2" class="inst">{instance_label(r)}</td>' if k == 0 else ""
            change = (f'<td class="num chg">{pct(ig["total_weighted_tardiness"], rule["total_weighted_tardiness"])}</td>'
                      f'<td class="num chg">{pct(ig["total_waiting"], rule["total_waiting"])}</td>') if r is ig else \
                     '<td class="num chg muted">—</td><td class="num chg muted">—</td>'
            body.append(
                f'<tr class="{"pair-end" if k == 1 else ""}">{first}<td class="meth">{method_cell(r["method"])}</td>'
                f'<td class="num"><span class="ok">{"Feasible" if r["feasible"] == "True" else "No"}</span></td>'
                f'<td class="num{" best" if best_twt else ""}">{num(r["total_weighted_tardiness"])}</td>'
                f'<td class="num{" best" if best_wait else ""}">{num(r["total_waiting"])}</td>'
                f'<td class="num">{seconds(r["runtime_s"])}</td>{change}</tr>')
    cpu = sorted({r["cpu"] for r in rows})
    settings = []
    for method in ("rule", "ig"):
        mrows = [p[0] if method == "rule" else p[1] for p in pairs]
        stops = sorted({r["stopping_rule"].split(";")[0] for r in mrows})
        caps = sorted({r["time_limit_s"] for r in mrows})
        cap_text = _join([f"{num(float(c))} s" if c.replace(".", "", 1).isdigit() else c for c in caps])
        settings.append(f"{METHOD_LABELS[method]}: {_join(stops)}; time limit {cap_text}")
    return f"""
<section>
  <h2><span class="n">2</span>Deterministic comparison</h2>
  <p class="lead">Both methods solved the same {len(pairs)} instances with exact processing times. The
  feasibility, weighted tardiness, and waiting values below were recomputed by the independent checker
  from each decision file. Run time is the method's own measurement, which the checker cannot recompute.</p>
  <table class="data">
    <thead><tr><th>Instance</th><th>Method</th><th class="num">Checker</th><th class="num">Weighted tardiness</th>
    <th class="num">Waiting between stages</th><th class="num">Run time</th>
    <th class="num">Tardiness vs rule</th><th class="num">Waiting vs rule</th></tr></thead>
    <tbody>{''.join(body)}</tbody>
  </table>
  <p class="note">Bold marks the lower value for each instance. Weighted tardiness and waiting are in
  weighted minutes and minutes. Run time covers the method only, not reading input or writing output.
  Computer (processor): {esc(_join(cpu))}. {esc('. '.join(settings))}.</p>
  <h3>How results change with instance size</h3>
  <p>{esc(size_paragraph(pairs))}</p>
  <figure><img src="{figure}" alt="Bar charts of weighted tardiness and waiting for both methods on each instance">
  <figcaption>Source: results/figures/comparison_bars.png (written by pixi run compare).</figcaption></figure>
</section>"""


def stress_wins(per: list[dict], key: str) -> tuple[int, int]:
    by = {(r["method"], r["scenario"]): r[key] for r in per}
    scenarios = sorted({r["scenario"] for r in per})
    return sum(by[("ig", s)] < by[("rule", s)] for s in scenarios), len(scenarios)


def stress_section(stress: list[dict]) -> str:
    rows, paras, figures = [], [], []
    for s in stress:
        m, cv = s["manifest"], s["manifest"]["cv"]
        for method in ("rule", "ig"):
            r = s["summary"][method]
            bad = int(r["infeasible_scenarios"])
            rows.append(
                f'<tr class="{"pair-end" if method == "ig" else ""}">'
                + (f'<td rowspan="2" class="inst">CV {cv:g}<span class="sub">{int(r["scenarios"])} scenarios</span></td>'
                   if method == "rule" else "")
                + f'<td class="meth">{method_cell(method)}</td>'
                f'<td class="num muted">{num(r["plan_total_weighted_tardiness"])}</td>'
                f'<td class="num">{num(r["mean_total_weighted_tardiness"])}</td>'
                f'<td class="num">{num(r["p90_total_weighted_tardiness"])}</td>'
                f'<td class="num muted">{num(r["plan_total_waiting"])}</td>'
                f'<td class="num">{num(r["mean_total_waiting"])}</td>'
                f'<td class="num">{num(r["p90_total_waiting"])}</td>'
                f'<td class="num">{"<span class=ok>0</span>" if bad == 0 else f"<span class=bad>{bad}</span>"}'
                f' of {int(r["scenarios"])}</td></tr>')
        tw, n = stress_wins(s["per"], "total_weighted_tardiness")
        ww, _ = stress_wins(s["per"], "total_waiting")
        rule, ig = s["summary"]["rule"], s["summary"]["ig"]
        short = {"rule": "the rule's", "ig": "Iterated Greedy's"}
        worse = [short.get(k, k) for k, r in s["summary"].items()
                 if r["mean_total_weighted_tardiness"] > r["plan_total_weighted_tardiness"]]
        paras.append(
            f"At CV {cv:g}, Iterated Greedy had lower weighted tardiness than the rule in {tw} of {n} scenarios "
            f"and lower waiting in {ww} of {n}. Its mean weighted tardiness was "
            f"{reduction(ig['mean_total_weighted_tardiness'], rule['mean_total_weighted_tardiness']):.0f}% below "
            f"the rule's ({num(ig['mean_total_weighted_tardiness'])} against "
            f"{num(rule['mean_total_weighted_tardiness'])} weighted minutes)."
            + (" On average, both plans did worse than on the exact data." if len(worse) > 1
               else f" On average, {worse[0]} plan did worse than on the exact data." if worse else ""))
        figures.append(f'<figure><img src="{s["plot"]}" alt="Per-scenario results at CV {cv:g}">'
                       f'<figcaption>CV {cv:g}: one dot per scenario; dashed lines are each plan\'s value on the '
                       f'exact data. Source: {esc(s["label"])}/stress_per_scenario.png.</figcaption></figure>')
    # The lead describes every CV at once, so the runs must share instance, scenario count, and seed.
    shared = {(s["manifest"]["source_instance"], s["manifest"]["scenarios"], s["manifest"]["seed"]) for s in stress}
    if len(shared) > 1:
        raise ReportError(f"stress runs differ in instance, scenario count, or seed ({sorted(shared)}); "
                          "the report compares CVs only on the same setup.")
    m = stress[0]["manifest"]
    factor = m["factor"].split(", CV")[0]  # e.g. "independent lognormal, mean 1"
    setups = "; ".join(f"CV {s['manifest']['cv']:g}: sample mean {s['manifest']['factor_sample_mean']:.4f}, "
                       f"sample CV {s['manifest']['factor_sample_cv']:.4f}" for s in stress)
    return f"""
<section>
  <h2><span class="n">3</span>Stress test: how the plans hold up when times vary</h2>
  <p class="lead">Each method's plan for the {esc(INSTANCE_LABELS.get(m['source_instance'], m['source_instance']).lower())}
  instance was run unchanged under {m['scenarios']} scenarios at each level of variability, in which every
  processing time was multiplied by a random factor ({esc(factor)}). The job order stays fixed, and each operation starts as soon
  as the job and the machine are both free. Scenarios were saved to files from seed {m['seed']} before either
  plan ran, and every executed schedule was checked by the independent checker.</p>
  <table class="data">
    <thead>
      <tr><th rowspan="2">Variability</th><th rowspan="2">Method</th>
      <th colspan="3" class="grp">Weighted tardiness</th><th colspan="3" class="grp">Waiting between stages</th>
      <th rowspan="2" class="num">Scenarios breaking a hard constraint</th></tr>
      <tr><th class="num">Exact data</th><th class="num">Mean</th><th class="num">90th pct</th>
      <th class="num">Exact data</th><th class="num">Mean</th><th class="num">90th pct</th></tr>
    </thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <p class="note">CV is the coefficient of variation of the factor (standard deviation divided by mean).
  Realized factors: {esc(setups)}. The 90th percentile is numpy's default (linear interpolation). Option 6 has no hard
  time windows, so a violation would mean the executed schedule broke a line constraint.</p>
  {''.join(f'<p>{esc(p)}</p>' for p in paras)}
  {''.join(figures)}
</section>"""


def whole(v: float) -> str:
    """Round half up to a whole number, with thousands separators (Python's round() would
    send 0.5 to the even neighbour)."""
    return f"{int(Decimal(repr(float(v))).quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,}"


def about_hundred(v: float) -> str:
    """Round half up to the nearest hundred, for "about 3,000"."""
    return f"{int(Decimal(repr(float(v))).scaleb(-2).quantize(Decimal('1'), rounding=ROUND_HALF_UP)) * 100:,}"


def recommendation_text(pairs: list[tuple[dict, dict]], stress: list[dict]) -> list[tuple[str, str]]:
    """John and James's recommendation, word for word, with every number generated from the
    results files. The text also makes word claims ("every case", "all", "doubled", "waits less
    on every bigger case"); each one is checked here, and the report is not written if the
    data no longer support it, so the wording can never disagree with the data either."""
    small_rule, small_ig = pairs[0]
    large_rule, large_ig = pairs[-1]
    base, high = stress[0], stress[-1]
    medium = next((p for p in pairs if p[0]["instance"] == base["manifest"]["source_instance"]), None)
    if medium is None:
        raise ReportError("comparison.csv has no row for the stress test's instance")
    med_rule, med_ig = medium
    b_rule, b_ig = base["summary"]["rule"], base["summary"]["ig"]
    h_rule, h_ig = high["summary"]["rule"], high["summary"]["ig"]
    w0, n0 = stress_wins(base["per"], "total_weighted_tardiness")
    w1, n1 = stress_wins(high["per"], "total_weighted_tardiness")
    twt, wait = "total_weighted_tardiness", "total_waiting"
    cut = lambda s: reduction(s["summary"]["ig"][f"mean_{twt}"], s["summary"]["rule"][f"mean_{twt}"])
    slip = lambda r: r[f"mean_{twt}"] / r[f"plan_{twt}"] if r[f"plan_{twt}"] else float("inf")

    claims = [
        ("it beat the rule on every case", all(ig[twt] < rule[twt] for rule, ig in pairs)),
        ("it won all scenarios at the base variability", w0 == n0),
        ("it is a tighter plan that slips more in percentage terms", slip(b_ig) > slip(b_rule)),
        ("on the smallest case jobs waited longer with Iterated Greedy", small_ig[wait] > small_rule[wait]),
        ("it waits less on every bigger case", all(ig[wait] < rule[wait] for rule, ig in pairs[1:])),
        ("the higher variability run doubled the variation",
         abs(high["manifest"]["cv"] - 2 * base["manifest"]["cv"]) < 1e-9),
        ("it still won all scenarios at the higher variability", w1 == n1),
        ("its edge dropped at the higher variability", cut(high) < cut(base)),
    ]
    broken = [c for c, ok in claims if not ok]
    if broken:
        raise ReportError("the recommendation text no longer matches the results: "
                          + "; ".join(f"it says {c}, but the data do not" for c in broken)
                          + ". Rewrite the text in recommendation_text (report.py).")

    return [
        ("Recommended method",
         f"We’d tell the planner to switch to Iterated Greedy. It beat the current due date rule on every case "
         f"we gave it, from {small_ig['jobs']} jobs up to {large_ig['jobs']}, and it won all {w0} out of {n0} "
         f"scenarios when we made the processing times unpredictable. Every schedule it made was checked by our "
         f"own independent checker, so these aren’t just numbers the method is saying about itself."),
        ("Expected benefit",
         f"On the {med_ig['jobs']} job line, the planner can expect about "
         f"{about_hundred(b_rule[f'mean_{twt}'] - b_ig[f'mean_{twt}'])} fewer weighted minutes of lateness. When "
         f"the times varied, the rule averaged {whole(b_rule[f'mean_{twt}'])} and Iterated Greedy averaged "
         f"{whole(b_ig[f'mean_{twt}'])}, which is about {whole(cut(base))}% less lateness. On the exact data it "
         f"saves {whole(med_rule[twt] - med_ig[twt])}, and on the {large_ig['jobs']} job case it goes from "
         f"{whole(large_rule[twt])} down to {whole(large_ig[twt])}."),
        ("Tradeoff accepted",
         f"The plan takes up to about {whole(max(ig['runtime_s'] for _, ig in pairs))} seconds to build instead "
         f"of being instant, and it’s harder to explain than just sorting by due date. It’s also a tighter plan, "
         f"so when times run long it slips more in percentage terms, going from {whole(b_ig[f'plan_{twt}'])} on "
         f"paper to {whole(b_ig[f'mean_{twt}'])} on average. On the tiny {small_ig['jobs']} job case, jobs "
         f"actually waited longer between stages, {whole(small_ig[wait])} minutes compared to "
         f"{whole(small_rule[wait])}. We think that’s worth it, because it waits less on every bigger case and "
         f"still wins every scenario."),
        ("When this would change",
         f"If processing times got a lot less predictable than what we tested, we’d want to look again. When we "
         f"doubled the variation, Iterated Greedy still won all {w1} scenarios, but its edge dropped from about "
         f"{whole(cut(base))}% to about {whole(cut(high))}%. So if the line got even messier than that, or if the "
         f"plant cared more about how long jobs wait than about late orders, the gap could keep closing and the "
         f"simple rule might start to make more sense."),
    ]


def recommendation_section(pairs: list[tuple[dict, dict]], stress: list[dict]) -> str:
    boxes = "".join(f'<div class="rec"><div class="rec-h">{esc(h)}</div><p>{esc(t)}</p></div>'
                    for h, t in recommendation_text(pairs, stress))
    return f"""
<section>
  <h2><span class="n">4</span>Recommendation</h2>
  <p class="lead">Written by John and James. Every number in this section is generated from the results
  files, and the report checks that each claim in the text still holds before it is written.</p>
  {boxes}
</section>"""


def headline(pairs: list[tuple[dict, dict]], stress: list[dict]) -> str:
    rule, ig = next((p for p in pairs if p[0]["instance"] == stress[0]["manifest"]["source_instance"]), pairs[-1])
    s0, s1 = stress[0], stress[-1]
    w0, n0 = stress_wins(s0["per"], "total_weighted_tardiness")
    w1, n1 = stress_wins(s1["per"], "total_weighted_tardiness")
    big_rule, big_ig = pairs[-1]
    tiles = [
        (num(ig["total_weighted_tardiness"]), f"weighted tardiness with Iterated Greedy on the "
         f"{INSTANCE_LABELS.get(ig['instance'], ig['instance']).lower()} instance, against "
         f"{num(rule['total_weighted_tardiness'])} with the rule"),
        (f"{w0} of {n0}", f"scenarios at CV {s0['manifest']['cv']:g} where Iterated Greedy had lower weighted "
         f"tardiness ({w1} of {n1} at CV {s1['manifest']['cv']:g})"),
        (seconds(big_ig["runtime_s"]), f"Iterated Greedy run time on the largest instance "
         f"({big_ig['jobs']} jobs); the rule took {seconds(big_rule['runtime_s'])}"),
    ]
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><div class="big">{esc(b)}</div><div class="cap">{esc(c)}</div></div>'
        for b, c in tiles) + "</div>"


CSS = """
:root{--ink:#0b0b0b;--ink2:#52514e;--line:#e4e3df;--paper:#ffffff;--bg:#f4f3f0;--card:#fcfcfb;
--rule:#2a78d6;--ig:#eb6834;--ok:#0f7a52;--bad:#b42318;color-scheme:light}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 "Segoe UI",-apple-system,BlinkMacSystemFont,
"Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
.page{max-width:1040px;margin:32px auto;background:var(--paper);border:1px solid var(--line);border-radius:6px;
padding:44px 56px 36px}
header{border-bottom:2px solid var(--ink);padding-bottom:18px;margin-bottom:8px}
.kicker{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2);margin:0 0 6px}
h1{font-size:28px;line-height:1.2;margin:0 0 6px;font-weight:650}
.byline{color:var(--ink2);margin:0;font-size:14px}
h2{font-size:20px;margin:40px 0 10px;font-weight:650;display:flex;align-items:baseline;gap:10px}
h2 .n{display:inline-block;min-width:26px;height:26px;line-height:26px;text-align:center;border-radius:50%;
background:var(--ink);color:#fff;font-size:13px;font-weight:600}
h3{font-size:15px;margin:22px 0 6px;font-weight:650}
p{margin:0 0 12px;max-width:78ch}
.lead{color:var(--ink)}
.note{font-size:13px;color:var(--ink2)}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:22px 0 4px}
.tile{border:1px solid var(--line);border-radius:6px;padding:14px 16px;background:var(--card)}
.big{font-size:26px;font-weight:650;font-variant-numeric:tabular-nums;line-height:1.2}
.cap{font-size:13px;color:var(--ink2);margin-top:4px}
table.data{width:100%;border-collapse:collapse;margin:14px 0 10px;font-size:14px}
table.data th{font-size:12px;font-weight:600;color:var(--ink2);text-align:left;padding:8px 8px;
border-bottom:1px solid var(--ink);vertical-align:bottom}
table.data th.grp{text-align:center;border-bottom:1px solid var(--line)}
table.data td{padding:8px 8px;border-bottom:1px solid var(--line);vertical-align:middle}
table.data tr.pair-end td{border-bottom:1px solid #c9c7c1}
td.inst{font-weight:600;white-space:nowrap}
td.meth{white-space:nowrap}
.sub{display:block;font-weight:400;font-size:12px;color:var(--ink2)}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.best{font-weight:700}
.muted{color:var(--ink2)}
.chg{color:var(--ink2)}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;vertical-align:0}
.m-rule{background:var(--rule)}.m-ig{background:var(--ig)}
.ok{color:var(--ok);font-weight:700}.bad{color:var(--bad);font-weight:700}
figure{margin:18px 0 8px;border:1px solid var(--line);border-radius:6px;background:var(--card);padding:12px}
figure img{width:100%;height:auto;display:block}
figcaption{font-size:12px;color:var(--ink2);margin-top:8px}
.rec{border:1px solid var(--line);border-left:4px solid var(--ink);background:var(--card);border-radius:6px;
padding:14px 18px;margin:12px 0}
.rec-h{font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--ink2);margin-bottom:6px}
.rec p{margin:0;max-width:none}
footer{margin-top:36px;padding-top:14px;border-top:1px solid var(--line);font-size:12px;color:var(--ink2)}
code{font-family:Consolas,"SF Mono",Menlo,monospace;font-size:.92em}
@media (max-width:760px){.page{padding:24px 18px;margin:0;border-radius:0}.tiles{grid-template-columns:1fr}}
@media print{body{background:#fff}.page{border:0;margin:0;padding:0;max-width:none}section{break-inside:auto}
figure,table,.rec,.tile{break-inside:avoid}}
"""


def build_report(results: Path) -> str:
    rows = load_comparison(results)
    pairs = pairs_by_instance(rows)
    stress = [load_stress(results, name) for name in STRESS_DIRS]
    # The stress plans are re-solved by pixi run stress; they must match the comparison's.
    by = {(r["method"], r["instance"]): r for r in rows}
    for s in stress:
        inst = s["manifest"]["source_instance"]
        for method, summ in s["summary"].items():
            comp = by.get((method, inst))
            for key in ("total_weighted_tardiness", "total_waiting"):
                if comp is not None and abs(comp[key] - summ[f"plan_{key}"]) > 1e-9:
                    raise ReportError(f"{s['label']}/stress_summary.csv: {method} plan {key} "
                                      f"{summ[f'plan_{key}']} differs from comparison.csv ({comp[key]}) on {inst}. "
                                      "Rerun pixi run compare and pixi run stress.")
    figure = image_data_uri(results / "figures" / "comparison_bars.png", "pixi run compare")
    decision = (
        "A production planner chooses the order in which jobs enter a flow line where every job visits "
        "every stage in the same order and jobs cannot pass one another, so the order chosen at the first "
        "stage holds at every stage. The tool picks one sequence for all stages. Its goal is low total "
        "weighted tardiness: how late each job finishes at the last stage past its due date (zero if it is "
        "on time), weighted by how important the job is. "
        "It also reports total waiting between stages, which shows how much work piles up on the line. "
        "Two methods are compared: the course's rule to beat (earliest due date first) and Iterated Greedy, "
        "a published search method (Ruiz and Stützle) adapted to weighted tardiness. Both decisions are "
        "verified by a separate checker before any result is reported.")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Line sequencing decision: results report</title>
<style>{CSS}</style></head>
<body><div class="page">
<header>
  <p class="kicker">OM 522 Team Project · Option 6</p>
  <h1>Which job sequence should the line run?</h1>
  <p class="byline">Results report for the flow line sequencing tool · John Romei and James Conte</p>
</header>
{headline(pairs, stress)}
<section>
  <h2><span class="n">1</span>The decision</h2>
  <p>{esc(decision)}</p>
</section>
{comparison_section(rows, figure)}
{stress_section(stress)}
{recommendation_section(pairs, stress)}
<footer>Generated by <code>pixi run report</code> from <code>results/comparison.csv</code>,
<code>results/figures/comparison_bars.png</code>, and <code>{'</code>, <code>'.join(f'results/{d}/' for d in STRESS_DIRS)}</code>.
Every number is read from those files. To refresh: <code>pixi run compare</code>, <code>pixi run stress</code>,
<code>pixi run stress --cv 0.4</code>, then <code>pixi run report</code>.</footer>
</div></body></html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="report", description="Write the self-contained results report")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--out", type=Path, default=None, help="default <results-dir>/report.html")
    args = parser.parse_args(argv)
    out = args.out or args.results_dir / "report.html"
    try:
        page = build_report(args.results_dir)
    except ReportError as err:
        print(f"Report not written: {err}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {out} ({out.stat().st_size / 1024:,.0f} KB, self-contained)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
