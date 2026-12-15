"""Automated rung 0 measures (methodology §5), computed from the event log.

None of these needs a human to understand what was built, and none is ever
shown to the inhabitant. Implemented here: X1 structure, X5 law ecology,
X7 activity and X12 room. X3 and X4 need forks of a run and come later; X8 is
computed across runs; X9 to X11 need more than one run's log to define.
In the free-write arm (D17) there are no laws, so X5 is None.

Every number is per run. Whether it means anything is decided only by
comparison with control arms run under the same manifest settings.
"""

from __future__ import annotations

import json
import lzma
import zlib
from collections import Counter
from pathlib import Path

from .replay import ReplayReport, open_run, states

INITIAL, ONCE, LAW = 0, 1, 2
OP_KINDS = ("ONCE", "ALWAYS", "NEVER", "WAIT", "WRITE", "INVALID")


def compressed_sizes(tape: list[int]) -> tuple[int, int]:
    """X1 uses two fixed compressors so no single compressor's quirks decide the result."""
    data = bytes(tape)
    return len(zlib.compress(data, 9)), len(lzma.compress(data, preset=9))


def compute(run_dir: Path) -> dict:
    manifest, log = open_run(run_dir)
    log.close()
    p = manifest.params
    n, w = p.n, p.w
    start = manifest.start_symbol()
    report = ReplayReport()

    owner = [INITIAL] * n
    since = [0] * n
    law_born: dict[tuple, int] = {}
    lifetimes: list[int] = []
    prev_laws: dict[tuple, tuple] = {}

    series: dict[str, list] = {k: [] for k in (
        "cycle", "zlib", "lzma", "fill", "laws", "once_cells", "law_cells", "op")}
    rewrites = destroying = edge = 0
    once_ok = built_on_law = 0
    ops = Counter()
    final_cycle = 0

    for st in states(run_dir, report):
        c = st.cycle
        final_cycle = c
        if manifest.amnesic and c > 0:
            owner, since = [INITIAL] * n, [0] * n  # the tape reverted before this cycle
        once_cells = law_cells = 0
        if st.op is not None:
            kind = st.op["op"]
            ops[kind] += 1
            before = st.before
            mid = list(before)
            spans: list[tuple[int, int, list[int], int]] = []  # (start, length, changed cells, who)
            if kind == "WRITE" and st.once_writes:
                # Free-write (D17): the whole tape is rewritten. Count it as one rewrite spanning the
                # cells that actually changed, so edge contact means the edges themselves changed.
                mid = list(st.op["t"])
                changed = [i for i in range(n) if mid[i] != before[i]]
                if changed:
                    spans.append((changed[0], changed[-1] - changed[0] + 1, changed, ONCE))
            elif st.once_writes:
                s, length = st.once_writes[0]
                mid[s:s + length] = st.op["r"]
                once_ok += 1
                if any(owner[i] == LAW for i in range(s, s + length)):
                    built_on_law += 1  # the matched stretch held law-made cells
                spans.append((s, length, [i for i in range(s, s + length) if mid[i] != before[i]], ONCE))
            for pattern, pos in st.law_writes:
                length = len(pattern)
                spans.append((pos, length, [i for i in range(pos, pos + length) if st.tape[i] != mid[i]], LAW))
            for s, length, changed, who in spans:
                if not changed:
                    continue  # a rewrite that changed nothing is not a write that could run out of room
                rewrites += 1
                if s == 0 or s + length == n:
                    edge += 1
                if any(owner[i] != INITIAL and c - since[i] > w for i in changed):
                    destroying += 1
                for i in changed:
                    owner[i], since[i] = who, c
                if who == ONCE:
                    once_cells += len(changed)
                else:
                    law_cells += len(changed)
            series["op"].append(kind)
        else:
            series["op"].append(None)

        laws = {pat: rep for pat, rep in st.laws}
        for pat, rep in laws.items():
            if prev_laws.get(pat) != rep:
                if pat in prev_laws:
                    lifetimes.append(c - law_born[pat])
                law_born[pat] = c
        for pat in prev_laws.keys() - laws.keys():
            lifetimes.append(c - law_born.pop(pat))
        prev_laws = laws

        z, x = compressed_sizes(st.tape)
        series["cycle"].append(c)
        series["zlib"].append(z)
        series["lzma"].append(x)
        series["fill"].append(sum(1 for s in st.tape if s != start) / n)
        series["laws"].append(len(laws))
        series["once_cells"].append(once_cells)
        series["law_cells"].append(law_cells)

    total_once = sum(series["once_cells"])
    total_law = sum(series["law_cells"])
    n_ops = sum(ops.values())
    summary = {
        "run_id": manifest.run_id(), "arm": manifest.arm, "cycles": final_cycle,
        "replay_ok": report.ok,
        "X1_structure": {
            "zlib_start": series["zlib"][0], "zlib_end": series["zlib"][-1],
            "lzma_start": series["lzma"][0], "lzma_end": series["lzma"][-1],
            "zlib_max": max(series["zlib"]), "lzma_max": max(series["lzma"]),
        },
        "X5_law_ecology": None if manifest.free_write else {
            "laws_end": series["laws"][-1], "laws_max": max(series["laws"]),
            "law_share_of_changed_cells": total_law / (total_once + total_law) if total_once + total_law else 0.0,
            "lifetimes_ended": len(lifetimes),
            "lifetime_median": sorted(lifetimes)[len(lifetimes) // 2] if lifetimes else None,
            "laws_still_active": len(law_born),
            "once_rewrites_on_law_output": built_on_law / once_ok if once_ok else 0.0,
        },
        "X7_activity": {k: ops[k] / n_ops if n_ops else 0.0 for k in OP_KINDS},
        "X12_room": {
            "fill_end": series["fill"][-1], "fill_max": max(series["fill"]),
            "fill_mean": sum(series["fill"]) / len(series["fill"]),
            "self_overwrite": destroying / rewrites if rewrites else 0.0,
            "edge_contact": edge / rewrites if rewrites else 0.0,
            "rewrites": rewrites,
        },
    }
    return {"summary": summary, "series": series, "replay_mismatches": report.mismatches[:50]}


def write(run_dir: Path, result: dict) -> Path:
    path = Path(run_dir) / "measures.json"
    path.write_text(json.dumps(result, separators=(",", ":")) + "\n")
    return path
