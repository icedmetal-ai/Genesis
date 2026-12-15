"""Build the replay viewer for one run: a single static HTML file (design §15).

Everything the page shows comes from the run's event log and measures, after
the log's hash chain and the replay have been checked. The page needs no
server and no network, so it can be published next to the log. It shows the
run ID only, never a name (D9), and it shows the law list to observers even
when the inhabitant never saw it, with a note saying so.
"""

from __future__ import annotations

import json
from pathlib import Path

from experiments.log import EventLog
from experiments.manifest import load as load_manifest
from experiments.measures import compute, write
from substrate.encoding import Encoding

TEMPLATE = Path(__file__).with_name("template.html")
MAX_POINTS = 2000  # measure series are thinned to this many points for the charts
MARKER_KINDS = {"tripwire", "operator", "budget", "error", "end"}


def _thin(series: dict[str, list], limit: int) -> dict[str, list]:
    n = len(series["cycle"])
    step = max(1, -(-n // limit))
    keep = list(range(0, n, step))
    if keep[-1] != n - 1:
        keep.append(n - 1)
    return {k: [v[i] for i in keep] for k, v in series.items() if k != "op"}


def collect(run_dir: Path) -> dict:
    run_dir = Path(run_dir)
    manifest = load_manifest(run_dir / "manifest.yaml")
    enc = Encoding.build(manifest.encoding, manifest.params.k)
    log = EventLog(run_dir / "events.sqlite", readonly=True)
    chain_ok, chain_msg = log.verify()

    tapes: list[str] = []
    ops: list[str | None] = []
    results: list[str | None] = []
    fired: list[int] = []
    lawsets: list[list] = []
    lawset_index: dict[str, int] = {}
    lawset_of: list[int] = []
    markers: list[dict] = []
    pending = {"op": None, "result": None, "fired": 0}

    for ev in log.events():
        p = ev.payload
        if ev.kind == "operation":
            pending["op"] = p["text"]
        elif ev.kind == "result":
            pending["result"] = p["result"]
        elif ev.kind == "tick":
            pending["fired"] = len(p["fired"])
        elif ev.kind == "snapshot":
            tapes.append(p["tape"])
            ops.append(pending["op"])
            results.append(pending["result"])
            fired.append(pending["fired"])
            key = json.dumps(p["laws"])
            if key not in lawset_index:
                lawset_index[key] = len(lawsets)
                lawsets.append(p["laws"])
            lawset_of.append(lawset_index[key])
            pending = {"op": None, "result": None, "fired": 0}
        elif ev.kind in MARKER_KINDS:
            label = {
                "tripwire": lambda: f"tripwire {p['name']} ({p['action']}): {p['detail']}",
                "operator": lambda: f"operator {p['action']}",
                "budget": lambda: f"budget exhausted: {p['exhausted']}",
                "error": lambda: f"error ({p['kind']}): {p['message']}",
                "end": lambda: f"{p['state']}: {p['reason']}",
            }[ev.kind]()
            markers.append({"cycle": ev.cycle, "kind": ev.kind, "label": label})
    log.close()

    measures = compute(run_dir)
    write(run_dir, measures)
    return {
        "run": {
            "id": manifest.run_id(), "arm": manifest.arm, "exploratory": manifest.exploratory,
            "params": manifest.params.model_dump(), "start_symbol": manifest.start_symbol(),
            "glyphs": list(enc.glyphs), "op_naming": manifest.encoding.op_naming,
            "rendering_seed": manifest.encoding.rendering_seed, "substrate_seed": manifest.substrate_seed,
            "actor": manifest.actor.kind, "laws_visible_to_inhabitant": manifest.visible_laws,
            "amnesic": manifest.amnesic, "chain_ok": chain_ok, "chain_msg": chain_msg,
            "replay_ok": measures["summary"]["replay_ok"], "cycles": len(tapes) - 1,
            "manifest_hash": manifest.hash(),
        },
        "tapes": tapes, "ops": ops, "results": results, "fired": fired,
        "lawsets": lawsets, "lawset_of": lawset_of, "markers": markers,
        "series": _thin(measures["series"], MAX_POINTS), "summary": measures["summary"],
    }


def build(run_dir: Path, out: Path | None = None) -> Path:
    data = collect(run_dir)
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text().replace("__RUN_ID__", data["run"]["id"]).replace("__DATA__", payload)
    out = Path(out) if out else Path(run_dir) / "report.html"
    out.write_text(html)
    return out
