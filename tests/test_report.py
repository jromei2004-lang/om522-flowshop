"""Tests for pixi run report."""

import csv
import re
import shutil
from pathlib import Path

import pytest

from flowshop import report

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
NEEDED = [Path("comparison.csv"), Path("figures", "comparison_bars.png")] + [
    Path(d, *parts) for d in report.STRESS_DIRS
    for parts in (("scenarios", "manifest.json"), ("stress_summary.csv",), ("stress_per_scenario.csv",),
                  ("stress_per_scenario.png",))]


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def copy_results(dest: Path) -> Path:
    for rel in NEEDED:
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RESULTS / rel, dest / rel)
    return dest


def rewrite_csv(path: Path, change) -> None:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    fields = list(rows[0])
    for r in rows:
        change(r)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_report_is_self_contained_and_has_every_section():
    page = report.build_report(RESULTS)
    assert not re.search(r'(src|href)="https?:', page)   # no internet needed
    assert "@import" not in page and "<script" not in page
    assert page.count('src="data:image/png;base64,') == 3  # comparison + two stress plots
    for heading in ("The decision", "Deterministic comparison", "How results change with instance size",
                    "Stress test", "Recommendation"):
        assert heading in page
    assert "TODO" not in page
    assert page.count('<div class="rec">') == 4
    for item in ("Recommended method", "Expected benefit", "Tradeoff accepted", "When this would change"):
        assert item in page


def test_rounding_is_half_up():
    assert report.whole(2.5) == "3" and report.whole(91.72) == "92" and report.whole(3277.0166) == "3,277"
    assert report.about_hundred(3005.6) == "3,000" and report.about_hundred(3050) == "3,100"


def test_recommendation_numbers_follow_the_files(tmp_path):
    results = copy_results(tmp_path)
    rewrite_csv(results / "stress" / "stress_summary.csv",
                lambda r: r.update(mean_total_weighted_tardiness="3999.6") if r["method"] == "rule" else None)
    text = dict(report.recommendation_text(
        report.pairs_by_instance(report.load_comparison(results)),
        [report.load_stress(results, n) for n in report.STRESS_DIRS]))
    assert "the rule averaged 4,000 and" in text["Expected benefit"]


def test_recommendation_refuses_a_claim_the_data_break(tmp_path):
    """The text says Iterated Greedy won all scenarios; make it lose one and the report must stop."""
    results = copy_results(tmp_path)
    per = results / "stress_cv0.4" / "stress_per_scenario.csv"
    rewrite_csv(per, lambda r: r.update(total_weighted_tardiness="999999")
                if r["method"] == "ig" and r["scenario"] == "1" else None)
    with pytest.raises(report.ReportError, match="still won all scenarios at the higher variability"):
        report.build_report(results)


def test_report_is_deterministic():
    assert report.build_report(RESULTS) == report.build_report(RESULTS)


def test_numbers_come_from_the_files(tmp_path):
    """Change values in copies of the results files: the report must follow them."""
    """Change values in copies of the results files: the report must follow them. Expected
    values come from the copied files, so the test still holds after results are rerun."""
    results = copy_results(tmp_path)
    comp = {(r["method"], r["instance"]): r for r in read_rows(results / "comparison.csv")}
    largest = max((r for r in comp.values() if r["method"] == "ig"), key=lambda r: int(r["jobs"]))
    rule_large = comp[("rule", largest["instance"])]
    old_twt = report.num(float(largest["total_weighted_tardiness"]))
    old_mean = report.num(float({r["method"]: r for r in read_rows(
        results / "stress_cv0.4" / "stress_summary.csv")}["ig"]["mean_total_weighted_tardiness"]))
    before = report.build_report(results)
    assert old_twt in before and old_mean in before
    waiting_lower = sum(float(comp[("ig", i)]["total_waiting"]) < float(comp[("rule", i)]["total_waiting"])
                        for m, i in comp if m == "ig")

    # Values no run produced: weighted tardiness 1 below the rule's, waiting 1 above it.
    new_twt = float(rule_large["total_weighted_tardiness"]) - 1.25
    new_wait = float(rule_large["total_waiting"]) + 1
    def set_large(**values):
        def change(r):
            if r["method"] == "ig" and r["instance"] == largest["instance"]:
                r.update({k: str(v) for k, v in values.items()})
        rewrite_csv(results / "comparison.csv", change)

    set_large(total_weighted_tardiness=new_twt)
    rewrite_csv(results / "stress_cv0.4" / "stress_summary.csv",
                lambda r: r.update(mean_total_weighted_tardiness="1234.5") if r["method"] == "ig" else None)
    after = report.build_report(results)
    assert report.num(new_twt) in after and old_twt not in after
    assert "1,234.5" in after and old_mean not in after

    # Waiting above the rule on the largest case: the size paragraph must say so. (The full
    # report refuses this data, because the recommendation says it waits less on every
    # bigger case; see test_recommendation_refuses_a_claim_the_data_break.)
    set_large(total_waiting=new_wait)
    text = report.size_paragraph(report.pairs_by_instance(report.load_comparison(results)))
    was_lower = float(largest["total_waiting"]) < float(rule_large["total_waiting"])
    assert f"lower with Iterated Greedy on {waiting_lower - was_lower} of 4 instances" in text
    assert f"at {report.num(new_wait)} against {report.num(float(rule_large['total_waiting']))}" in text
    with pytest.raises(report.ReportError, match="waits less on every bigger case"):
        report.build_report(results)


def test_stress_plan_must_match_comparison(tmp_path):
    results = copy_results(tmp_path)
    rewrite_csv(results / "stress" / "stress_summary.csv",
                lambda r: r.update(plan_total_weighted_tardiness="1") if r["method"] == "rule" else None)
    with pytest.raises(report.ReportError, match="differs from comparison.csv"):
        report.build_report(results)


def test_no_absolute_paths_in_report(tmp_path):
    results = copy_results(tmp_path)
    page = report.build_report(results.resolve())
    assert str(tmp_path) not in page and tmp_path.as_posix() not in page


def test_bad_value_gives_clean_message(tmp_path):
    results = copy_results(tmp_path)
    rewrite_csv(results / "comparison.csv", lambda r: r.update(runtime_s=""))
    with pytest.raises(report.ReportError, match="comparison.csv, column runtime_s"):
        report.build_report(results)


def test_size_paragraph_avoids_universal_claims():
    text = report.size_paragraph(report.pairs_by_instance(report.load_comparison(RESULTS)))
    assert "not a rule that holds for every line" in text
    for word in ("always", "never fails", "guarantee", "optimal", "every line will"):
        assert word not in text.lower()


def test_missing_file_is_named(tmp_path, capsys):
    results = copy_results(tmp_path)
    (results / "stress_cv0.4" / "stress_summary.csv").unlink()
    assert report.main(["--results-dir", str(results)]) == 1
    err = capsys.readouterr().err
    assert "stress_summary.csv" in err and "pixi run stress --cv 0.4" in err
    assert not (results / "report.html").exists()


def test_infeasible_decision_is_refused(tmp_path):
    results = copy_results(tmp_path)
    rewrite_csv(results / "comparison.csv",
                lambda r: r.update(feasible="False") if r["method"] == "ig" else None)
    with pytest.raises(report.ReportError, match="not feasible"):
        report.build_report(results)
