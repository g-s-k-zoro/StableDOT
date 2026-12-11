"""Read-only access to paper_evidence/tables for building tables and checking quoted numbers.

Every number that appears in Sections 4-5 is fetched through these helpers, so that the prose can be
diffed against the evidence bundle (see check_numbers.py)."""
import csv
from pathlib import Path

EV = Path(__file__).resolve().parents[2] / "paper_evidence" / "tables"


def _rows(name):
    with open(EV / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


T2, T3, T4 = _rows("T2_synthetic_stratified.csv"), _rows("T3_synthetic_stats_hv.csv"), _rows("T4_cross_version_gv.csv")
T5, T6, T7 = _rows("T5_github_stratified.csv"), _rows("T6_github_stats_hv.csv"), _rows("T7_llm_multiturn.csv")
T8, T9, T10 = _rows("T8_elk_comparison.csv"), _rows("T9_runtime_and_ablation.csv"), _rows("T10_sensitivity.csv")
T11, T12 = _rows("T11_llm_turn1_diagnosis.csv"), _rows("T12_github_shuffle_control.csv")


def f(x):
    return float(x) if x not in ("", None) else None


def strat(rows, sl, method, col):
    r = [x for x in rows if x["slice"] == sl and x["method"] == method]
    assert len(r) == 1, (sl, method, len(r))
    return f(r[0][col])


def llm(scope, method, col):
    r = [x for x in T7 if x["turn_scope"] == scope and x["method"] == method]
    assert len(r) == 1, (scope, method, len(r))
    return f(r[0][col])


def stat(rows, scope, category, name, gv=None):
    r = [x for x in rows if x["scope"] == scope and x["category"] == category and x["comparison_or_metric"] == name
         and (gv is None or x.get("gv_version") == gv)]
    assert len(r) == 1, (scope, category, name, len(r))
    return r[0]


def t3(scope, category, name, gv="14.1.2"):
    return stat(T3, scope, category, name, gv)


def t6(scope, category, name):
    return stat(T6, scope, category, name)


from decimal import Decimal, ROUND_HALF_UP


def fmt(x, nd=3):
    """Round half up on the decimal string (so 0.6445 -> 0.645), as used for every number in the prose and tables."""
    q = Decimal(1).scaleb(-nd)
    return str(Decimal(str(x)).quantize(q, rounding=ROUND_HALF_UP))
