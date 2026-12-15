"""Compare conditions within a batch (methodology §6 analysis, X8).

For each comparison the batch spec names (a treatment condition against a
control), within each sweep cell (tape size, encoding, ...), and for each
summary measure: the difference in means across seeds, a bootstrap 95%
confidence interval, a permutation p-value, and Holm correction across the
measures of that comparison and cell. Then, for X8, whether each difference
points the same way under every encoding.

Everything here is exploratory unless the batch was registered as
confirmatory after a freeze (methodology §2). Small seed counts give wide
intervals; the output says how many seeds each number rests on.
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .batch import batch_dir, members
from .batch import BatchSpec
from .measures import compute

# The per-run numbers compared between conditions. Paths into the measures summary.
METRICS = [
    ("X1_structure", "zlib_end"), ("X1_structure", "lzma_end"),
    ("X12_room", "fill_mean"), ("X12_room", "self_overwrite"), ("X12_room", "edge_contact"),
    ("X5_law_ecology", "laws_end"), ("X5_law_ecology", "law_share_of_changed_cells"),
    ("X7_activity", "WAIT"), ("X7_activity", "INVALID"),
]
BOOTSTRAP = 5000
PERMUTATIONS = 5000


def _metric(summary: dict, group: str, key: str) -> float | None:
    g = summary.get(group)
    return None if g is None else g.get(key)


def bootstrap_ci(a: list[float], b: list[float], rng: random.Random) -> tuple[float, float]:
    diffs = sorted(mean(rng.choices(a, k=len(a))) - mean(rng.choices(b, k=len(b))) for _ in range(BOOTSTRAP))
    return diffs[int(0.025 * BOOTSTRAP)], diffs[int(0.975 * BOOTSTRAP) - 1]


def permutation_p(a: list[float], b: list[float], rng: random.Random) -> float:
    observed = abs(mean(a) - mean(b))
    pooled, na = a + b, len(a)
    hits = 0
    for _ in range(PERMUTATIONS):
        rng.shuffle(pooled)
        if abs(mean(pooled[:na]) - mean(pooled[na:])) >= observed - 1e-12:
            hits += 1
    return (hits + 1) / (PERMUTATIONS + 1)


def holm(pvalues: list[float]) -> list[float]:
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted = [0.0] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def summaries(runs_dir: Path, name: str) -> list[dict]:
    """Each member with its measures summary (computed and saved if missing)."""
    out = []
    for m in members(runs_dir, name):
        run_dir = Path(runs_dir) / m["run_id"]
        path = run_dir / "measures.json"
        if not (run_dir / "events.sqlite").exists():
            continue
        if path.exists():
            summary = json.loads(path.read_text())["summary"]
        else:
            result = compute(run_dir)
            path.write_text(json.dumps(result, separators=(",", ":")) + "\n")
            summary = result["summary"]
        out.append({**m, "summary": summary})
    return out


def compare(runs_dir: Path, name: str, seed: int = 0) -> dict:
    spec = BatchSpec.model_validate(json.loads((batch_dir(runs_dir, name) / "spec.json").read_text()))
    rows = summaries(runs_dir, name)
    sweep_keys = list(spec.sweep)
    by_cell: dict[tuple, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_cell[tuple(r.get(k) for k in sweep_keys)][r["condition"]].append(r["summary"])

    rng = random.Random(seed)
    results = []
    for comp in spec.compare:
        for cell, groups in sorted(by_cell.items(), key=lambda kv: str(kv[0])):
            t_runs, c_runs = groups.get(comp.treatment, []), groups.get(comp.control, [])
            if len(t_runs) < 2 or len(c_runs) < 2:
                continue
            entries = []
            for group, key in METRICS:
                a = [_metric(s, group, key) for s in t_runs]
                b = [_metric(s, group, key) for s in c_runs]
                if any(v is None for v in a + b):
                    continue  # not defined for one of the arms (e.g. laws in free-write)
                lo, hi = bootstrap_ci(a, b, rng)
                entries.append({"measure": f"{group}.{key}", "treatment_mean": mean(a), "control_mean": mean(b),
                                "difference": mean(a) - mean(b), "ci95": [lo, hi],
                                "p": permutation_p(a, b, rng), "n": [len(a), len(b)]})
            for e, adj in zip(entries, holm([e["p"] for e in entries])):
                e["p_holm"] = adj
            results.append({"treatment": comp.treatment, "control": comp.control,
                             "cell": dict(zip(sweep_keys, cell)), "measures": entries})

    invariance = _invariance(results, sweep_keys)
    report = {"batch": name, "exploratory": spec.exploratory, "comparisons": results, "x8_invariance": invariance}
    out = batch_dir(runs_dir, name) / "comparison.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    return report


def _invariance(results: list[dict], sweep_keys: list[str]) -> list[dict]:
    """X8: does each difference point the same way under every encoding, holding the rest of the cell fixed?"""
    enc_keys = [k for k in sweep_keys if k.startswith("encoding.")]
    if not enc_keys:
        return []
    rest = [k for k in sweep_keys if k not in enc_keys]
    signs: dict[tuple, list[int]] = defaultdict(list)
    for r in results:
        base = (r["treatment"], r["control"], tuple(r["cell"].get(k) for k in rest))
        for e in r["measures"]:
            d = e["difference"]
            signs[base + (e["measure"],)].append(0 if abs(d) < 1e-12 else (1 if d > 0 else -1))
    out = []
    for (t, c, rest_vals, measure), s in sorted(signs.items(), key=lambda kv: str(kv[0])):
        out.append({"treatment": t, "control": c, "cell": dict(zip(rest, rest_vals)), "measure": measure,
                    "encodings": len(s), "same_direction": len(set(s)) == 1 and s[0] != 0})
    return out


def table(report: dict) -> str:
    """A plain-text table of the comparisons, for the terminal."""
    lines = [f"batch {report['batch']} ({'exploratory' if report['exploratory'] else 'confirmatory'})"]
    for r in report["comparisons"]:
        cell = ", ".join(f"{k}={v}" for k, v in r["cell"].items())
        lines.append(f"\n{r['treatment']} vs {r['control']}  [{cell}]")
        lines.append(f"  {'measure':42} {'diff':>9} {'95% CI':>21} {'p (Holm)':>9}  n")
        for e in r["measures"]:
            lo, hi = e["ci95"]
            lines.append(f"  {e['measure']:42} {e['difference']:9.3f} [{lo:8.3f}, {hi:8.3f}] {e['p_holm']:9.3f}  "
                         f"{e['n'][0]}/{e['n'][1]}")
    return "\n".join(lines)
